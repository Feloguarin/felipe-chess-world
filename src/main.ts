import './styles.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { Chess, Move, PieceSymbol, Square } from 'chess.js';
import { SoundFX } from './audio';
import { chooseBestMove } from './chessAi';
import { FelipeHostAnimator } from './hostAnimator';
import { applyHostLook } from './hostLook';
import { setupStudioRig } from './lighting';
import { VFXManager } from './vfx';

const TILE_SIZE = 1.05;
const BOARD_HALF = 4.2;
// Bust placement on the pedestal (mirrors HOST_WORLD / HOST_SCALE in tools/blender/build_felipe.py)
const HOST_Y = 2.0;
const HOST_SCALE = 0.86;
const FILES = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'] as const;

/** Chess side: 'w' is the porcelain White set and moves first, 'b' is the Indigo set. */
type Side = 'w' | 'b';

const SIDE_LABEL: Record<Side, string> = { w: 'White', b: 'Indigo' };
const SIDE_SWATCH: Record<Side, string> = { w: 'white', b: 'indigo' };

const PIECE_UNICODE: Record<Side, Record<PieceSymbol, string>> = {
  w: { p: '♙', r: '♖', n: '♘', b: '♗', q: '♕', k: '♔' },
  b: { p: '♟', r: '♜', n: '♞', b: '♝', q: '♛', k: '♚' },
};

const MESH_KEY_MAP: Record<Side, Record<PieceSymbol, string>> = {
  w: {
    p: 'Mesh_Pawn_White',
    r: 'Mesh_Rook_White',
    n: 'Mesh_Knight_White',
    b: 'Mesh_Bishop_White',
    q: 'Mesh_Queen_White',
    k: 'Mesh_King_White',
  },
  b: {
    p: 'Mesh_Pawn_Indigo',
    r: 'Mesh_Rook_Indigo',
    n: 'Mesh_Knight_Indigo',
    b: 'Mesh_Bishop_Indigo',
    q: 'Mesh_Queen_Indigo',
    k: 'Mesh_King_Indigo',
  },
};

interface PieceVisual {
  mesh: THREE.Object3D;
  square: Square;
  color: Side;
  type: PieceSymbol;
  baseRotY: number;
}

interface ActiveTween {
  piece: PieceVisual;
  from: THREE.Vector3;
  to: THREE.Vector3;
  progress: number;
  duration: number;
  isKnight: boolean;
  onComplete: () => void;
}

interface FloatingProp {
  obj: THREE.Object3D;
  baseY: number;
  baseRotY: number;
  speed: number;
  amp: number;
  phase: number;
  spin: number;
}

interface DropletFall {
  obj: THREE.Object3D;
  startY: number;
  speed: number;
  phase: number;
}

interface CameraPreset {
  name: string;
  pos: THREE.Vector3;
  target: THREE.Vector3;
}

const CAMERA_PRESETS: CameraPreset[] = [
  { name: 'Hero', pos: new THREE.Vector3(-4.9, 8.4, 15.2), target: new THREE.Vector3(0.0, 1.5, -0.8) },
  { name: 'Tactical', pos: new THREE.Vector3(0.0, 12.6, 8.8), target: new THREE.Vector3(0.0, 0.2, 0.0) },
  { name: 'Felipe', pos: new THREE.Vector3(-1.6, 4.9, 5.4), target: new THREE.Vector3(0.0, 3.25, -5.65) },
  { name: 'Low Melt', pos: new THREE.Vector3(-6.8, 3.4, 9.6), target: new THREE.Vector3(0.2, 0.7, 0.4) },
];

class FelipeChessGame {
  private canvas: HTMLCanvasElement;
  private renderer: THREE.WebGLRenderer;
  private scene: THREE.Scene;
  private camera: THREE.PerspectiveCamera;
  private controls: OrbitControls;
  private composer: EffectComposer;

  private sfx = new SoundFX();
  private vfx: VFXManager;
  private host: FelipeHostAnimator | null = null;
  private chess = new Chess();

  private piecePrototypes = new Map<string, THREE.Object3D>();
  private boardPieces = new Map<Square, PieceVisual>();
  private pieceGroup = new THREE.Group();

  private floatingProps: FloatingProp[] = [];
  private droplets: DropletFall[] = [];
  private activeTweens: ActiveTween[] = [];

  private selectedSquare: Square | null = null;
  private hoveredSquare: Square | null = null;
  private legalMovesForSelected: Move[] = [];
  private hintMove: { from: Square; to: Square } | null = null;
  private pendingPromotion: { from: Square; to: Square } | null = null;

  private difficulty: 1 | 2 | 3 = 2;
  private aiThinking = false;
  // The player's set is drawn at random for every game; White always moves first.
  private playerColor: Side = 'w';
  private sideOverride: Side | null = null;
  private gameId = 0;
  private camPresetIdx = 0;
  private camTransition: { pos: THREE.Vector3; target: THREE.Vector3; active: boolean } = {
    pos: CAMERA_PRESETS[0].pos.clone(),
    target: CAMERA_PRESETS[0].target.clone(),
    active: false,
  };

  // Interactive ground markers
  private markerGroup = new THREE.Group();
  private hoverRing: THREE.Mesh;
  private selectRing: THREE.Mesh;
  private lastMoveFromMesh: THREE.Mesh;
  private lastMoveToMesh: THREE.Mesh;
  private legalMarkers: THREE.Mesh[] = [];
  private hintMarkers: THREE.Mesh[] = [];

  private raycaster = new THREE.Raycaster();
  private pointer = new THREE.Vector2();
  private boardHitPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(8.4, 8.4),
    new THREE.MeshBasicMaterial({ visible: false }),
  );
  private pointerDownPos = new THREE.Vector2();

  private clock = new THREE.Clock();

  // HUD elements
  private turnTextEl = document.getElementById('turn-text');
  private turnSwatchEl = document.getElementById('turn-swatch');
  private capPlayerEl = document.getElementById('cap-player');
  private capHostEl = document.getElementById('cap-host');
  private moveListEl = document.getElementById('move-list');
  private promoModal = document.getElementById('promo-modal');
  private gameoverModal = document.getElementById('gameover-modal');
  private gameoverTitle = document.getElementById('gameover-title');
  private gameoverQuote = document.getElementById('gameover-quote');
  private gameoverBadge = document.getElementById('gameover-badge');

  constructor() {
    this.canvas = document.getElementById('scene-canvas') as HTMLCanvasElement;

    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(window.innerWidth, window.innerHeight);

    this.scene = new THREE.Scene();

    this.camera = new THREE.PerspectiveCamera(40, window.innerWidth / window.innerHeight, 0.1, 180);
    // ?cam=Felipe (or Tactical, Low Melt) opens on that camera preset; ?photo=1 hides the UI;
    // ?side=white or ?side=indigo fixes the player's set instead of drawing it at random
    const query = new URLSearchParams(window.location.search);
    if (query.get('photo')) document.body.classList.add('photo-mode');
    const sideParam = query.get('side')?.toLowerCase();
    if (sideParam === 'white') this.sideOverride = 'w';
    else if (sideParam === 'indigo' || sideParam === 'black') this.sideOverride = 'b';
    const camParam = query.get('cam');
    const startIdx = Math.max(0, CAMERA_PRESETS.findIndex((p) => p.name.toLowerCase() === camParam?.toLowerCase()));
    this.camPresetIdx = startIdx;
    this.camera.position.copy(CAMERA_PRESETS[startIdx].pos);

    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.target.copy(CAMERA_PRESETS[startIdx].target);
    const camBtn = document.getElementById('btn-cam');
    if (camBtn) camBtn.textContent = `Camera: ${CAMERA_PRESETS[startIdx].name}`;
    this.controls.minDistance = 4.5;
    this.controls.maxDistance = 30;
    this.controls.maxPolarAngle = Math.PI * 0.56;
    this.controls.addEventListener('start', () => {
      this.camTransition.active = false;
    });

    // Post-processing with subtle Pixar bloom
    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    const bloom = new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.16, 0.55, 0.92);
    this.composer.addPass(bloom);
    this.composer.addPass(new OutputPass());

    this.buildSkyDome();
    this.setupLighting();

    this.vfx = new VFXManager(this.scene);

    this.boardHitPlane.rotation.x = -Math.PI / 2;
    this.boardHitPlane.position.y = 0.02;
    this.scene.add(this.boardHitPlane);
    this.scene.add(this.pieceGroup);
    this.scene.add(this.markerGroup);

    // Build reusable square rings
    this.hoverRing = this.createRingMarker(0x22e3ee, 0.44, 0.48, 0.55);
    this.selectRing = this.createRingMarker(0xf4258c, 0.40, 0.48, 0.95);
    this.lastMoveFromMesh = this.createTileGlow(0x22e3ee, 0.22);
    this.lastMoveToMesh = this.createTileGlow(0xf4258c, 0.25);
    this.hoverRing.visible = false;
    this.selectRing.visible = false;
    this.lastMoveFromMesh.visible = false;
    this.lastMoveToMesh.visible = false;
    this.markerGroup.add(this.hoverRing, this.selectRing, this.lastMoveFromMesh, this.lastMoveToMesh);

    this.bindUI();
    void this.loadAssets();
    this.animate();
  }

  private createRingMarker(color: number, innerR: number, outerR: number, opacity: number): THREE.Mesh {
    const geo = new THREE.RingGeometry(innerR, outerR, 36);
    geo.rotateX(-Math.PI / 2);
    const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity, side: THREE.DoubleSide });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.y = 0.025;
    return mesh;
  }

  private createTileGlow(color: number, opacity: number): THREE.Mesh {
    const geo = new THREE.PlaneGeometry(TILE_SIZE * 0.92, TILE_SIZE * 0.92);
    geo.rotateX(-Math.PI / 2);
    const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.y = 0.014;
    return mesh;
  }

  private buildSkyDome(): void {
    const skyGeo = new THREE.SphereGeometry(85, 32, 24);
    const skyMat = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        uTopLeft: { value: new THREE.Color(0x16b8eb) },
        uMid: { value: new THREE.Color(0x4b74d6) },
        uBotRight: { value: new THREE.Color(0x4c3ab0) },
      },
      vertexShader: `
        varying vec3 vWorldPos;
        void main() {
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorldPos = wp.xyz;
          gl_Position = projectionMatrix * viewMatrix * wp;
        }
      `,
      fragmentShader: `
        uniform vec3 uTopLeft;
        uniform vec3 uMid;
        uniform vec3 uBotRight;
        varying vec3 vWorldPos;
        void main() {
          vec3 dir = normalize(vWorldPos);
          float diag = clamp((-dir.x * 0.45 + dir.y * 0.75 + 0.55), 0.0, 1.0);
          vec3 col = mix(uBotRight, uMid, smoothstep(0.0, 0.55, diag));
          col = mix(col, uTopLeft, smoothstep(0.45, 1.0, diag));
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    });
    this.scene.add(new THREE.Mesh(skyGeo, skyMat));
  }

  private setupLighting(): void {
    setupStudioRig(this.renderer, this.scene, { target: new THREE.Vector3(0, 0.5, -1.2) });
  }

  private async loadAssets(): Promise<void> {
    const loader = new GLTFLoader();
    const progressBar = document.getElementById('progress-bar');
    const progressLabel = document.getElementById('progress-label');
    const loadingScreen = document.getElementById('loading-screen');

    const progressMap = { board: 0, host: 0, pieces: 0 };
    const updateProgress = () => {
      const pct = Math.round(((progressMap.board + progressMap.host + progressMap.pieces) / 3) * 100);
      if (progressBar) progressBar.style.width = `${pct}%`;
      if (progressLabel) progressLabel.textContent = `${pct}%`;
    };

    const loadGLB = (url: string, key: keyof typeof progressMap) =>
      loader.loadAsync(url, (evt) => {
        if (evt.total > 0) {
          progressMap[key] = evt.loaded / evt.total;
          updateProgress();
        }
      });

    const [boardGltf, hostGltf, piecesGltf] = await Promise.all([
      loadGLB('./models/chess_board.glb', 'board'),
      loadGLB('./models/felipe_host.glb', 'host'),
      loadGLB('./models/chess_pieces.glb', 'pieces'),
    ]);

    progressMap.board = progressMap.host = progressMap.pieces = 1;
    updateProgress();

    // 1. Add Melting Chessboard Island + Sky Props
    const boardScene = boardGltf.scene;
    boardScene.traverse((child) => {
      if ((child as THREE.Mesh).isMesh) {
        child.castShadow = true;
        child.receiveShadow = true;
      }
      if (child.name.startsWith('Orb_') || child.name.startsWith('Cloud_') || child.name.startsWith('Totem_Ring_')) {
        this.floatingProps.push({
          obj: child,
          baseY: child.position.y,
          baseRotY: child.rotation.y,
          speed: 0.9 + Math.random() * 0.7,
          amp: child.name.startsWith('Cloud_') ? 0.16 : 0.24,
          phase: Math.random() * Math.PI * 2,
          spin: child.name.startsWith('Totem_Ring_') ? 0.8 : 0.0,
        });
      } else if (child.name.startsWith('Melt_Droplet_')) {
        this.droplets.push({
          obj: child,
          startY: child.position.y + 0.35,
          speed: 0.7 + Math.random() * 0.35,
          phase: Math.random() * 2.0,
        });
      }
    });
    this.scene.add(boardScene);

    // 2. Add 3D Host Felipe on his teal pedestal behind Rank 8
    const hostScene = hostGltf.scene;
    hostScene.position.set(0, HOST_Y, -5.65);
    hostScene.scale.setScalar(HOST_SCALE);
    applyHostLook(hostScene);
    this.scene.add(hostScene);
    this.host = new FelipeHostAnimator(hostScene, this.sfx);
    this.host.setBaseY(HOST_Y);

    // 3. Register all 12 Chess Piece Prototypes
    piecesGltf.scene.traverse((child) => {
      if (child.name.startsWith('Mesh_')) {
        child.traverse((sub) => {
          if ((sub as THREE.Mesh).isMesh) {
            sub.castShadow = true;
            sub.receiveShadow = true;
          }
        });
        this.piecePrototypes.set(child.name, child);
      }
    });

    this.startNewGame(true);

    if (loadingScreen) {
      setTimeout(() => loadingScreen.classList.add('fade-out'), 220);
    }
  }

  private get aiColor(): Side {
    return this.playerColor === 'w' ? 'b' : 'w';
  }

  // The player always sits on the camera side and Felipe behind the far rank, so the board
  // is laid out from the player's point of view: turned half a circle when they play Indigo.
  private squareToWorld(sq: Square): THREE.Vector3 {
    let colIdx = FILES.indexOf(sq[0] as (typeof FILES)[number]);
    let rankIdx = parseInt(sq[1], 10) - 1;
    if (this.playerColor === 'b') {
      colIdx = 7 - colIdx;
      rankIdx = 7 - rankIdx;
    }
    const x = -BOARD_HALF + (colIdx + 0.5) * TILE_SIZE;
    const z = BOARD_HALF - (rankIdx + 0.5) * TILE_SIZE;
    return new THREE.Vector3(x, 0.0, z);
  }

  private worldToSquare(point: THREE.Vector3): Square | null {
    let colIdx = Math.floor((point.x + BOARD_HALF) / TILE_SIZE);
    let rankIdx = Math.floor((BOARD_HALF - point.z) / TILE_SIZE);
    if (colIdx < 0 || colIdx > 7 || rankIdx < 0 || rankIdx > 7) return null;
    if (this.playerColor === 'b') {
      colIdx = 7 - colIdx;
      rankIdx = 7 - rankIdx;
    }
    return `${FILES[colIdx]}${rankIdx + 1}` as Square;
  }

  private spawnPieceVisual(sq: Square, color: Side, type: PieceSymbol): PieceVisual {
    const protoKey = MESH_KEY_MAP[color][type];
    const proto = this.piecePrototypes.get(protoKey);
    const mesh = proto ? proto.clone(true) : new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.3, 1.0));
    mesh.position.copy(this.squareToWorld(sq));

    // The player's pieces face away from the camera, Felipe's face the player
    const mine = color === this.playerColor;
    let baseRotY = mine ? 0 : Math.PI;
    if (type === 'n') {
      const inward = mesh.position.x < 0 ? -0.42 : 0.42;
      baseRotY += mine ? inward : -inward;
    }
    mesh.rotation.set(0, baseRotY, 0);
    mesh.userData.square = sq;
    mesh.traverse((c) => {
      c.userData.square = sq;
    });

    this.pieceGroup.add(mesh);
    const pv: PieceVisual = { mesh, square: sq, color, type, baseRotY };
    this.boardPieces.set(sq, pv);
    return pv;
  }

  private syncBoardFromChess(): void {
    for (const pv of this.boardPieces.values()) {
      this.pieceGroup.remove(pv.mesh);
    }
    this.boardPieces.clear();
    this.activeTweens = [];

    const board = this.chess.board();
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        const cell = board[r][c];
        if (!cell) continue;
        const sq = `${FILES[c]}${8 - r}` as Square;
        this.spawnPieceVisual(sq, cell.color, cell.type);
      }
    }
  }

  private clearLegalMarkers(): void {
    for (const m of this.legalMarkers) this.markerGroup.remove(m);
    this.legalMarkers = [];
  }

  private clearHintMarkers(): void {
    for (const m of this.hintMarkers) this.markerGroup.remove(m);
    this.hintMarkers = [];
    this.hintMove = null;
  }

  private showLegalMarkers(moves: Move[]): void {
    this.clearLegalMarkers();
    for (const m of moves) {
      const isCap = Boolean(m.captured);
      const ring = this.createRingMarker(isCap ? 0xf4258c : 0x22e3ee, isCap ? 0.30 : 0.14, isCap ? 0.45 : 0.24, 0.9);
      ring.position.copy(this.squareToWorld(m.to)).setY(0.025);
      ring.userData.targetMove = m;
      this.markerGroup.add(ring);
      this.legalMarkers.push(ring);
    }
  }

  private selectSquare(sq: Square): void {
    const pv = this.boardPieces.get(sq);
    if (!pv || pv.color !== this.playerColor || this.chess.turn() !== this.playerColor || this.aiThinking || this.chess.isGameOver()) {
      return;
    }
    this.selectedSquare = sq;
    this.legalMovesForSelected = this.chess.moves({ square: sq, verbose: true });
    this.selectRing.position.copy(this.squareToWorld(sq)).setY(0.028);
    this.selectRing.visible = true;
    this.showLegalMarkers(this.legalMovesForSelected);
    this.sfx.playSelect();
  }

  private deselect(): void {
    this.selectedSquare = null;
    this.legalMovesForSelected = [];
    this.selectRing.visible = false;
    this.clearLegalMarkers();
  }

  private executeMove(moveInput: { from: Square; to: Square; promotion?: PieceSymbol }, isPlayer: boolean): void {
    const move = this.chess.move(moveInput);
    if (!move) return;

    this.deselect();
    this.clearHintMarkers();

    this.lastMoveFromMesh.position.copy(this.squareToWorld(move.from)).setY(0.015);
    this.lastMoveToMesh.position.copy(this.squareToWorld(move.to)).setY(0.015);
    this.lastMoveFromMesh.visible = true;
    this.lastMoveToMesh.visible = true;

    const movingPiece = this.boardPieces.get(move.from);
    if (!movingPiece) {
      this.syncBoardFromChess();
      return;
    }

    // Remove captured piece (handles en passant too)
    if (move.captured) {
      let capSq: Square = move.to;
      if (move.flags.includes('e')) {
        const capRank = move.color === 'w' ? parseInt(move.to[1], 10) - 1 : parseInt(move.to[1], 10) + 1;
        capSq = `${move.to[0]}${capRank}` as Square;
      }
      const capVisual = this.boardPieces.get(capSq);
      if (capVisual) {
        this.vfx.emitCaptureBurst(this.squareToWorld(capSq), 28);
        this.pieceGroup.remove(capVisual.mesh);
        this.boardPieces.delete(capSq);
      }
      this.sfx.playCapture();
    } else {
      this.sfx.playMove();
    }

    // Update map ownership
    this.boardPieces.delete(move.from);
    movingPiece.square = move.to;
    movingPiece.mesh.userData.square = move.to;
    movingPiece.mesh.traverse((c) => {
      c.userData.square = move.to;
    });
    this.boardPieces.set(move.to, movingPiece);

    // Handle castling rook movement
    if (move.flags.includes('k') || move.flags.includes('q')) {
      const rank = move.color === 'w' ? '1' : '8';
      const rookFrom = (move.flags.includes('k') ? `h${rank}` : `a${rank}`) as Square;
      const rookTo = (move.flags.includes('k') ? `f${rank}` : `d${rank}`) as Square;
      const rookVis = this.boardPieces.get(rookFrom);
      if (rookVis) {
        this.boardPieces.delete(rookFrom);
        rookVis.square = rookTo;
        rookVis.mesh.userData.square = rookTo;
        this.boardPieces.set(rookTo, rookVis);
        this.activeTweens.push({
          piece: rookVis,
          from: rookVis.mesh.position.clone(),
          to: this.squareToWorld(rookTo),
          progress: 0,
          duration: 0.36,
          isKnight: false,
          onComplete: () => {},
        });
      }
    }

    const fromPos = movingPiece.mesh.position.clone();
    const toPos = this.squareToWorld(move.to);

    // Direct Felipe's eyes to the destination square!
    this.host?.lookAtBoard(toPos.x / BOARD_HALF, toPos.z / BOARD_HALF);

    this.activeTweens.push({
      piece: movingPiece,
      from: fromPos,
      to: toPos,
      progress: 0,
      duration: move.piece === 'n' ? 0.44 : 0.34,
      isKnight: move.piece === 'n',
      onComplete: () => {
        // Handle promotion visual swap
        if (move.promotion) {
          this.pieceGroup.remove(movingPiece.mesh);
          this.spawnPieceVisual(move.to, move.color, move.promotion);
          this.vfx.emitCaptureBurst(toPos, 32);
        }

        const inCheck = this.chess.inCheck();
        const isMate = this.chess.isCheckmate();
        const isOver = this.chess.isGameOver();

        if (inCheck && !isMate) this.sfx.playCheck();
        this.host?.reactToMove(move, isPlayer, inCheck, isMate);
        this.updateHUD();

        if (isOver) {
          this.showGameOver(isPlayer);
          return;
        }

        if (isPlayer && this.chess.turn() === this.aiColor) {
          this.triggerAiTurn();
        }
      },
    });
  }

  /** Deals the sets for a fresh game. White opens, so Felipe moves first when he draws it. */
  private startNewGame(firstGame: boolean): void {
    this.gameId++;
    this.playerColor = this.sideOverride ?? (Math.random() < 0.5 ? 'w' : 'b');
    this.chess.reset();
    this.aiThinking = false;
    this.pendingPromotion = null;
    this.deselect();
    this.clearHintMarkers();
    this.lastMoveFromMesh.visible = false;
    this.lastMoveToMesh.visible = false;
    this.promoModal?.classList.add('hidden');
    this.gameoverModal?.classList.add('hidden');
    this.syncBoardFromChess();
    this.updateHUD();

    const opener = firstGame ? 'Welcome to my melting chessboard!' : 'Fresh board!';
    if (this.playerColor === 'w') {
      this.host?.say(`${opener} You drew White, so you move first. Click a piece to play.`, 'excited', 1.6, 0.16);
    } else {
      this.host?.say(`${opener} I drew White this time, so I open. You play Indigo.`, 'excited', 1.6, 0.16);
      this.triggerAiTurn(firstGame ? 1400 : 900);
    }
  }

  private triggerAiTurn(delay = this.difficulty === 3 ? 520 : 420): void {
    this.aiThinking = true;
    this.updateHUD();
    const game = this.gameId;
    setTimeout(() => {
      if (game !== this.gameId) return; // a new game started while Felipe was thinking
      if (this.chess.isGameOver() || this.chess.turn() !== this.aiColor) {
        this.aiThinking = false;
        this.updateHUD();
        return;
      }
      const best = chooseBestMove(this.chess, this.difficulty, false);
      this.aiThinking = false;
      if (best) {
        this.executeMove({ from: best.from, to: best.to, promotion: best.promotion }, false);
      }
    }, delay);
  }

  private showGameOver(playerMovedLast: boolean): void {
    if (!this.gameoverModal || !this.gameoverTitle || !this.gameoverQuote || !this.gameoverBadge) return;
    if (this.chess.isCheckmate()) {
      const playerWon = playerMovedLast;
      this.sfx.playVictory(playerWon);
      this.gameoverBadge.textContent = playerWon ? 'VICTORY!' : 'DEFEAT';
      this.gameoverTitle.textContent = playerWon ? 'You Checkmated Felipe!' : 'Felipe Wins by Checkmate!';
      this.gameoverQuote.textContent = playerWon
        ? '"Masterclass! My mustache tips its curl to you."'
        : '"Good game! Remember: every loss is just opening theory for the rematch."';
    } else {
      this.gameoverBadge.textContent = 'DRAW';
      this.gameoverTitle.textContent = 'Stalemate / Draw!';
      this.gameoverQuote.textContent = '"Dead even! Care to break the tie?"';
    }
    this.gameoverModal.classList.remove('hidden');
  }

  private updateHUD(): void {
    if (this.turnTextEl && this.turnSwatchEl) {
      if (this.chess.isGameOver()) {
        this.turnTextEl.textContent = 'Match Over';
      } else if (this.aiThinking) {
        this.turnTextEl.textContent = 'Felipe is thinking...';
        this.turnSwatchEl.className = `turn-swatch ${SIDE_SWATCH[this.aiColor]}`;
      } else if (this.chess.turn() === this.playerColor) {
        this.turnTextEl.textContent = this.chess.inCheck()
          ? 'Your Move — IN CHECK!'
          : `Your Move (${SIDE_LABEL[this.playerColor]})`;
        this.turnSwatchEl.className = `turn-swatch ${SIDE_SWATCH[this.playerColor]}`;
      } else {
        this.turnTextEl.textContent = `Felipe's Turn (${SIDE_LABEL[this.aiColor]})`;
        this.turnSwatchEl.className = `turn-swatch ${SIDE_SWATCH[this.aiColor]}`;
      }
    }

    // Compute captured pieces from move history
    const history = this.chess.history({ verbose: true });
    const capByPlayer: string[] = [];
    const capByHost: string[] = [];
    for (const m of history) {
      if (m.captured) {
        const glyph = PIECE_UNICODE[m.color === 'w' ? 'b' : 'w'][m.captured];
        (m.color === this.playerColor ? capByPlayer : capByHost).push(glyph);
      }
    }
    if (this.capPlayerEl) this.capPlayerEl.textContent = capByPlayer.join(' ') || '—';
    if (this.capHostEl) this.capHostEl.textContent = capByHost.join(' ') || '—';

    if (this.moveListEl) {
      this.moveListEl.innerHTML = '';
      for (let i = 0; i < history.length; i += 2) {
        const num = document.createElement('span');
        num.className = 'move-num';
        num.textContent = `${i / 2 + 1}.`;
        const wMove = document.createElement('span');
        wMove.className = 'move-san';
        wMove.textContent = history[i].san;
        const bMove = document.createElement('span');
        bMove.className = 'move-san';
        bMove.textContent = history[i + 1]?.san ?? '';
        this.moveListEl.append(num, wMove, bMove);
      }
      this.moveListEl.scrollTop = this.moveListEl.scrollHeight;
    }
  }

  private bindUI(): void {
    window.addEventListener('resize', () => {
      this.camera.aspect = window.innerWidth / window.innerHeight;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(window.innerWidth, window.innerHeight);
      this.composer.setSize(window.innerWidth, window.innerHeight);
    });

    this.canvas.addEventListener('pointermove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      this.raycaster.setFromCamera(this.pointer, this.camera);
      const hit = this.raycaster.intersectObject(this.boardHitPlane);
      if (hit.length > 0) {
        const sq = this.worldToSquare(hit[0].point);
        this.hoveredSquare = sq;
        if (sq) {
          const wp = this.squareToWorld(sq);
          this.hoverRing.position.copy(wp).setY(0.024);
          this.hoverRing.visible = true;
          this.host?.lookAtBoard(wp.x / BOARD_HALF, wp.z / BOARD_HALF);
        } else {
          this.hoverRing.visible = false;
        }
      } else {
        this.hoveredSquare = null;
        this.hoverRing.visible = false;
      }
    });

    this.canvas.addEventListener('pointerdown', (e) => {
      this.pointerDownPos.set(e.clientX, e.clientY);
    });

    this.canvas.addEventListener('pointerup', (e) => {
      const dist = Math.hypot(e.clientX - this.pointerDownPos.x, e.clientY - this.pointerDownPos.y);
      if (dist > 6) return; // Ignore orbit drags!
      if (this.aiThinking || this.chess.turn() !== this.playerColor || this.chess.isGameOver() || this.pendingPromotion) return;

      const rect = this.canvas.getBoundingClientRect();
      this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      this.raycaster.setFromCamera(this.pointer, this.camera);

      // Check pieces first, then board plane
      const pieceHits = this.raycaster.intersectObjects(this.pieceGroup.children, true);
      let clickedSq: Square | null = null;
      if (pieceHits.length > 0 && pieceHits[0].object.userData.square) {
        clickedSq = pieceHits[0].object.userData.square as Square;
      } else {
        const boardHits = this.raycaster.intersectObject(this.boardHitPlane);
        if (boardHits.length > 0) {
          clickedSq = this.worldToSquare(boardHits[0].point);
        }
      }

      if (!clickedSq) {
        this.deselect();
        return;
      }

      // Check if clicked square is a legal move for currently selected piece
      if (this.selectedSquare) {
        const matchingMoves = this.legalMovesForSelected.filter((m) => m.to === clickedSq);
        if (matchingMoves.length > 0) {
          if (matchingMoves.some((m) => Boolean(m.promotion))) {
            this.pendingPromotion = { from: this.selectedSquare, to: clickedSq };
            this.promoModal?.classList.remove('hidden');
          } else {
            this.executeMove({ from: this.selectedSquare, to: clickedSq }, true);
          }
          return;
        }
      }

      const targetPiece = this.boardPieces.get(clickedSq);
      if (targetPiece && targetPiece.color === this.playerColor) {
        this.selectSquare(clickedSq);
      } else {
        this.deselect();
      }
    });

    // Difficulty segmented control
    document.querySelectorAll<HTMLButtonElement>('.seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.seg-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        this.difficulty = Number(btn.dataset.diff) as 1 | 2 | 3;
        const labels = {
          1: 'Chill mode! Just good vibes and creative openings.',
          2: 'Sharp mode! Now I actually turn on my tactical brain.',
          3: 'Master mode! No mercy from the mustache.',
        };
        this.host?.say(labels[this.difficulty], 'excited', 1.5, 0.14);
      });
    });

    // Camera Presets
    const btnCam = document.getElementById('btn-cam');
    btnCam?.addEventListener('click', () => {
      this.camPresetIdx = (this.camPresetIdx + 1) % CAMERA_PRESETS.length;
      const preset = CAMERA_PRESETS[this.camPresetIdx];
      this.camTransition = { pos: preset.pos.clone(), target: preset.target.clone(), active: true };
      btnCam.textContent = `Camera: ${preset.name}`;
      if (preset.name === 'Felipe') {
        this.host?.greet();
      }
    });

    // Ask Felipe Hint
    document.getElementById('btn-hint')?.addEventListener('click', () => {
      if (this.aiThinking || this.chess.turn() !== this.playerColor || this.chess.isGameOver()) return;
      const hint = chooseBestMove(this.chess, 2, true);
      if (!hint) return;
      this.clearHintMarkers();
      this.hintMove = { from: hint.from, to: hint.to };
      for (const sq of [hint.from, hint.to]) {
        const ring = this.createRingMarker(0xfbd737, 0.36, 0.48, 0.95);
        ring.position.copy(this.squareToWorld(sq)).setY(0.032);
        this.markerGroup.add(ring);
        this.hintMarkers.push(ring);
      }
      this.host?.say(`Psst! Try ${hint.san} (${hint.from} → ${hint.to}). Thank me later!`, 'excited', 1.7, 0.14);
    });

    // Undo Move
    document.getElementById('btn-undo')?.addEventListener('click', () => {
      if (this.aiThinking) return;
      // Always hand the move back to the player: take back Felipe's reply and their own move,
      // or just their own move if it ended the game. Felipe's opening move as White stays.
      const plies = this.chess.turn() === this.playerColor ? 2 : 1;
      if (this.chess.history().length < plies) return;
      for (let i = 0; i < plies; i++) this.chess.undo();
      this.deselect();
      this.clearHintMarkers();
      this.lastMoveFromMesh.visible = false;
      this.lastMoveToMesh.visible = false;
      this.gameoverModal?.classList.add('hidden');
      this.syncBoardFromChess();
      this.updateHUD();
      this.host?.say('Time rewind! Let us pretend that last move never happened.', 'happy', 1.4, 0.10);
    });

    // Sound Toggle
    const btnSound = document.getElementById('btn-sound');
    btnSound?.addEventListener('click', () => {
      this.sfx.enabled = !this.sfx.enabled;
      btnSound.textContent = `Sound: ${this.sfx.enabled ? 'On' : 'Off'}`;
    });

    // Reset / Play Again
    const resetGame = () => this.startNewGame(false);
    document.getElementById('btn-reset')?.addEventListener('click', resetGame);
    document.getElementById('btn-play-again')?.addEventListener('click', resetGame);

    // Promotion choice
    document.querySelectorAll<HTMLButtonElement>('.promo-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (!this.pendingPromotion) return;
        const promoPiece = (btn.dataset.piece || 'q') as PieceSymbol;
        const { from, to } = this.pendingPromotion;
        this.pendingPromotion = null;
        this.promoModal?.classList.add('hidden');
        this.executeMove({ from, to, promotion: promoPiece }, true);
      });
    });

    // Spacebar to greet Felipe
    window.addEventListener('keydown', (e) => {
      if (e.code === 'Space') {
        e.preventDefault();
        this.host?.greet();
      }
    });
  }

  private animate = (): void => {
    requestAnimationFrame(this.animate);
    const dt = Math.min(0.05, this.clock.getDelta());
    const elapsed = this.clock.elapsedTime;

    // 1. Update Host Felipe animations
    this.host?.update(dt, elapsed);

    // 2. Smooth camera preset glide
    if (this.camTransition.active) {
      this.camera.position.lerp(this.camTransition.pos, Math.min(1, dt * 4.5));
      this.controls.target.lerp(this.camTransition.target, Math.min(1, dt * 4.5));
      if (this.camera.position.distanceTo(this.camTransition.pos) < 0.04) {
        this.camTransition.active = false;
      }
    }
    this.controls.update();

    // 3. Animate floating orbs, clouds, and spinning ring totem
    for (const fp of this.floatingProps) {
      fp.obj.position.y = fp.baseY + Math.sin(elapsed * fp.speed + fp.phase) * fp.amp;
      if (fp.spin !== 0) {
        fp.obj.rotation.y = fp.baseRotY + elapsed * fp.spin;
      }
    }

    // 4. Animate falling molten board droplets
    for (const dr of this.droplets) {
      const cycle = ((elapsed * dr.speed + dr.phase) % 2.4) / 2.4;
      dr.obj.position.y = dr.startY - cycle * cycle * 1.45;
      const s = cycle < 0.15 ? cycle / 0.15 : cycle > 0.85 ? (1 - cycle) / 0.15 : 1.0;
      dr.obj.scale.setScalar(Math.max(0.05, s));
    }

    // 5. Animate hovered & selected piece float + pulsing markers
    for (const [sq, pv] of this.boardPieces.entries()) {
      const isTweening = this.activeTweens.some((t) => t.piece === pv);
      if (isTweening) continue;
      const isSelected = sq === this.selectedSquare;
      const isHovered = sq === this.hoveredSquare && pv.color === this.playerColor && this.chess.turn() === this.playerColor;
      const targetY = isSelected ? 0.24 + Math.sin(elapsed * 5.0) * 0.04 : isHovered ? 0.11 : 0.0;
      pv.mesh.position.y = THREE.MathUtils.lerp(pv.mesh.position.y, targetY, Math.min(1, dt * 12));
    }

    for (let i = 0; i < this.legalMarkers.length; i++) {
      const m = this.legalMarkers[i];
      const pulse = 0.92 + 0.12 * Math.sin(elapsed * 5.0 + i * 0.4);
      m.scale.setScalar(pulse);
    }

    if (this.hintMove) {
      for (const hm of this.hintMarkers) {
        hm.scale.setScalar(0.95 + 0.14 * Math.sin(elapsed * 6.5));
      }
    }

    // 6. Advance piece move arc tweens
    for (let i = this.activeTweens.length - 1; i >= 0; i--) {
      const tw = this.activeTweens[i];
      tw.progress = Math.min(1, tw.progress + dt / tw.duration);
      const t = tw.progress;
      const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;

      tw.piece.mesh.position.lerpVectors(tw.from, tw.to, ease);
      const arcHeight = tw.isKnight ? 1.35 : 0.42;
      tw.piece.mesh.position.y += Math.sin(t * Math.PI) * arcHeight;

      if (tw.isKnight) {
        tw.piece.mesh.rotation.y = tw.piece.baseRotY + Math.sin(t * Math.PI) * 0.45;
      }

      // Subtle squash & stretch
      const stretch = 1.0 + Math.sin(t * Math.PI) * 0.08;
      tw.piece.mesh.scale.set(1.0 / Math.sqrt(stretch), stretch, 1.0 / Math.sqrt(stretch));

      if (tw.progress >= 1) {
        tw.piece.mesh.position.copy(tw.to);
        tw.piece.mesh.rotation.y = tw.piece.baseRotY;
        tw.piece.mesh.scale.set(1, 1, 1);
        this.activeTweens.splice(i, 1);
        tw.onComplete();
      }
    }

    // 7. Update VFX particles
    this.vfx.update(dt, elapsed);

    this.composer.render();
  };
}

new FelipeChessGame();
