import * as THREE from 'three';
import type { Move } from 'chess.js';
import type { SoundFX } from './audio';

export type HostMood = 'happy' | 'thinking' | 'excited' | 'shocked';

interface PartRefs {
  root: THREE.Object3D;
  headPivot: THREE.Object3D | null;
  browL: THREE.Object3D | null;
  browR: THREE.Object3D | null;
  eyeL: THREE.Object3D | null;
  eyeR: THREE.Object3D | null;
  pupilL: THREE.Object3D | null;
  pupilR: THREE.Object3D | null;
  mustache: THREE.Object3D | null;
  lipU: THREE.Object3D | null;
  lipL: THREE.Object3D | null;
}

export class FelipeHostAnimator {
  private parts: PartRefs;
  private baseHeadRot = new THREE.Euler();
  private baseRootY = 1.30;
  private baseBrowLY = 0;
  private baseBrowRY = 0;
  private baseMustacheY = 0;
  private baseLipLY = 0;
  private baseEyeLScaleY = 1;
  private baseEyeRScaleY = 1;

  private targetLookX = 0;
  private targetLookY = 0;
  private curLookX = 0;
  private curLookY = 0;

  private mood: HostMood = 'happy';
  private moodTimer = 0;
  private talkTimer = 0;
  private bounceImpulse = 0;
  private nextBlinkIn = 2.6;
  private blinkProgress = -1;

  private hostLineEl: HTMLElement | null;
  private hostBubbleEl: HTMLElement | null;
  private sfx: SoundFX;

  constructor(hostRoot: THREE.Object3D, sfx: SoundFX) {
    this.sfx = sfx;
    this.hostLineEl = document.getElementById('host-line');
    this.hostBubbleEl = document.getElementById('host-bubble');

    const find = (name: string): THREE.Object3D | null => {
      let found: THREE.Object3D | null = null;
      hostRoot.traverse((c) => {
        if (!found && c.name === name) found = c;
      });
      return found;
    };

    const headPivot = find('Head_Pivot');
    if (headPivot) this.baseHeadRot.copy(headPivot.rotation);

    const browL = find('Eyebrow_L');
    const browR = find('Eyebrow_R');
    const eyeL = find('Eye_White_L');
    const eyeR = find('Eye_White_R');
    const pupilL = find('Pupil_L');
    const pupilR = find('Pupil_R');
    const mustache = find('Mustache_Main');
    const lipU = find('Lip_Upper');
    const lipL = find('Lip_Lower');

    this.baseRootY = hostRoot.position.y;
    if (browL) this.baseBrowLY = browL.position.y;
    if (browR) this.baseBrowRY = browR.position.y;
    if (mustache) this.baseMustacheY = mustache.position.y;
    if (lipL) this.baseLipLY = lipL.position.y;
    if (eyeL) this.baseEyeLScaleY = eyeL.scale.y;
    if (eyeR) this.baseEyeRScaleY = eyeR.scale.y;

    this.parts = {
      root: hostRoot,
      headPivot,
      browL,
      browR,
      eyeL,
      eyeR,
      pupilL,
      pupilR,
      mustache,
      lipU,
      lipL,
    };
  }

  public setBaseY(y: number): void {
    this.baseRootY = y;
  }

  /**
   * Directs Felipe's gaze toward normalized board coordinates (-1..1, -1..1).
   */
  public lookAtBoard(nx: number, nz: number): void {
    this.targetLookX = THREE.MathUtils.clamp(nx * 0.24, -0.32, 0.32);
    this.targetLookY = THREE.MathUtils.clamp(-0.08 - nz * 0.08, -0.22, 0.14);
  }

  public say(text: string, mood: HostMood = 'happy', talkDuration = 1.6, bounce = 0.12): void {
    this.mood = mood;
    this.moodTimer = Math.max(2.2, talkDuration + 0.6);
    this.talkTimer = talkDuration;
    this.bounceImpulse = bounce;

    if (this.hostLineEl) {
      this.hostLineEl.textContent = `"${text}"`;
    }
    if (this.hostBubbleEl) {
      this.hostBubbleEl.classList.remove('pop');
      void this.hostBubbleEl.offsetWidth;
      this.hostBubbleEl.classList.add('pop');
    }
    this.sfx.playHostChirp(mood);
  }

  public greet(): void {
    const greetings = [
      'Remember: life is a game. Play bold, and watch out for my Unicorn Knights!',
      'My mustache senses a brilliant tactical sacrifice coming up!',
      'Yes, the chessboard is melting. No, that will not save your King!',
      'Fun fact: my sweater patches give me +10 creativity on the back rank.',
    ];
    const line = greetings[Math.floor(Math.random() * greetings.length)];
    this.say(line, 'excited', 1.8, 0.18);
  }

  public reactToMove(move: Move, isPlayer: boolean, inCheck: boolean, isMate: boolean): void {
    if (isMate) {
      if (isPlayer) {
        this.say('Checkmate?! Bravo! You actually outsmarted the host!', 'shocked', 2.4, 0.24);
      } else {
        this.say('Checkmate! Victory for Team Porcelain! Fancy a rematch?', 'excited', 2.4, 0.25);
      }
      return;
    }

    if (inCheck) {
      this.say(
        isPlayer ? 'Whoa, Check! Careful, you just woke up my eyebrows!' : 'Check! Your King might want to find some cover!',
        'shocked',
        1.7,
        0.18,
      );
      return;
    }

    if (move.captured) {
      const capLinesPlayer = [
        `Ouch, nice capture on ${move.to}! My ${move.captured.toUpperCase()} felt that.`,
        `Smooth move taking on ${move.to}! Let me cook up a reply...`,
      ];
      const capLinesAi = [
        `Snatched on ${move.to}! Nothing personal, just good design.`,
        `Yoink! That piece is off the melting board!`,
      ];
      const pool = isPlayer ? capLinesPlayer : capLinesAi;
      this.say(pool[Math.floor(Math.random() * pool.length)], isPlayer ? 'shocked' : 'excited', 1.6, 0.16);
      return;
    }

    if (move.san.includes('O-O')) {
      this.say('Castling! Smart move tucking the King somewhere cozy.', 'happy', 1.5, 0.12);
      return;
    }

    if (move.piece === 'n' && Math.random() < 0.65) {
      this.say('Watch that Unicorn Knight leap! Majestic, right?', 'excited', 1.4, 0.14);
      return;
    }

    if (isPlayer) {
      const thinkLines = [
        `Interesting play, ${move.san}... Let me inspect the board.`,
        `Ooh, ${move.san}! Bold choice. My turn!`,
        `Hmm, ${move.san}... I see what you are planning.`,
      ];
      this.say(thinkLines[Math.floor(Math.random() * thinkLines.length)], 'thinking', 1.0, 0.06);
    } else {
      const aiLines = [
        `I'll answer with ${move.san}. Your move!`,
        `${move.san}! Let's keep the momentum flowing.`,
        `Boom, ${move.san}. What have you got next?`,
      ];
      if (Math.random() < 0.7) {
        this.say(aiLines[Math.floor(Math.random() * aiLines.length)], 'happy', 1.2, 0.09);
      }
    }
  }

  public update(dt: number, elapsed: number): void {
    const p = this.parts;

    // 1. Decay timers
    if (this.moodTimer > 0) {
      this.moodTimer -= dt;
      if (this.moodTimer <= 0) this.mood = 'happy';
    }
    if (this.talkTimer > 0) this.talkTimer = Math.max(0, this.talkTimer - dt);
    this.bounceImpulse = THREE.MathUtils.lerp(this.bounceImpulse, 0, Math.min(1, dt * 6));

    // 2. Idle breathing & excited bounce on root
    const breath = Math.sin(elapsed * 2.1) * 0.032;
    const excitedHop = this.mood === 'excited' ? Math.abs(Math.sin(elapsed * 6.5)) * 0.05 : 0;
    p.root.position.y = this.baseRootY + breath + excitedHop + this.bounceImpulse;

    // 3. Smooth head gaze tracking + mood tilt
    this.curLookX = THREE.MathUtils.lerp(this.curLookX, this.targetLookX, Math.min(1, dt * 5.0));
    this.curLookY = THREE.MathUtils.lerp(this.curLookY, this.targetLookY, Math.min(1, dt * 5.0));

    if (p.headPivot) {
      const thinkTilt = this.mood === 'thinking' ? 0.10 : this.mood === 'shocked' ? -0.06 : 0;
      const nod = Math.sin(elapsed * 1.4) * 0.02;
      p.headPivot.rotation.y = this.baseHeadRot.y + this.curLookX;
      p.headPivot.rotation.x = this.baseHeadRot.x - this.curLookY + nod;
      p.headPivot.rotation.z = THREE.MathUtils.lerp(p.headPivot.rotation.z, thinkTilt, Math.min(1, dt * 6));
    }

    // 4. Expressive Eyebrows
    let browLiftL = 0;
    let browLiftR = 0;
    if (this.mood === 'excited' || this.mood === 'shocked') {
      browLiftL = 0.065;
      browLiftR = 0.065;
    } else if (this.mood === 'thinking') {
      browLiftL = 0.055;
      browLiftR = -0.025; // Curious asymmetric arch!
    }
    if (p.browL) p.browL.position.y = THREE.MathUtils.lerp(p.browL.position.y, this.baseBrowLY + browLiftL, Math.min(1, dt * 10));
    if (p.browR) p.browR.position.y = THREE.MathUtils.lerp(p.browR.position.y, this.baseBrowRY + browLiftR, Math.min(1, dt * 10));

    // 5. Natural Blinking (every ~3-5 seconds)
    this.nextBlinkIn -= dt;
    if (this.nextBlinkIn <= 0 && this.blinkProgress < 0) {
      this.blinkProgress = 0;
      this.nextBlinkIn = 2.8 + Math.random() * 2.6;
    }
    let blinkSquash = 1.0;
    if (this.blinkProgress >= 0) {
      this.blinkProgress += dt * 7.5;
      if (this.blinkProgress >= 1.0) {
        this.blinkProgress = -1;
      } else {
        blinkSquash = 1.0 - 0.88 * Math.sin(this.blinkProgress * Math.PI);
      }
    }
    if (p.eyeL) p.eyeL.scale.y = this.baseEyeLScaleY * blinkSquash;
    if (p.eyeR) p.eyeR.scale.y = this.baseEyeRScaleY * blinkSquash;
    if (p.pupilL) p.pupilL.scale.y = blinkSquash;
    if (p.pupilR) p.pupilR.scale.y = blinkSquash;

    // 6. Mustache wiggle & talking mouth animation
    if (this.talkTimer > 0) {
      const chatter = Math.abs(Math.sin(elapsed * 22.0));
      if (p.mustache) p.mustache.position.y = this.baseMustacheY + chatter * 0.022;
      if (p.lipL) p.lipL.position.y = this.baseLipLY - chatter * 0.035;
    } else {
      if (p.mustache) p.mustache.position.y = THREE.MathUtils.lerp(p.mustache.position.y, this.baseMustacheY, Math.min(1, dt * 10));
      if (p.lipL) p.lipL.position.y = THREE.MathUtils.lerp(p.lipL.position.y, this.baseLipLY, Math.min(1, dt * 10));
    }
  }
}
