# Life is a Game: Felipe's 3D Chess World

An interactive Three.js 3D chess game hosted by a 3D designer-toy character modelled after Felipe Guarin's portfolio illustration (`Life is a Game`), complete with a melting cyan-to-magenta chessboard island and a full 32-piece designer chess set.

![Hero View](docs/screenshots/hero.png)

## Screenshots

| Felipe the Host | Reference vs. 3D Model |
| :---: | :---: |
| ![Felipe the Host Close-Up](docs/screenshots/felipe-host.png) | ![Reference illustration next to the 3D model](docs/screenshots/felipe-vs-reference.png) |

| Sculpted Hair, 3/4 View | Melting Board & Designer Pieces |
| :---: | :---: |
| ![Felipe's sculpted hair locks](docs/screenshots/felipe-hair.png) | ![Melting Chessboard Close-Up](docs/screenshots/melting-board.png) |

## Features

- **3D Host (Felipe)**: A designer-toy bust modelled procedurally in Blender to match the portfolio illustration (two-tone face, lightning-bolt eyes, tall pink nose, handlebar mustache, patched sweater) and rendered with soft, glossy Cinema 4D-style materials. He breathes, blinks, tracks your hovered squares with his gaze, wiggles his mustache while speaking, and reacts to captures, checks, Unicorn-Knight leaps, and checkmate.
- **Full Chess Rules & AI**: Powered by `chess.js` with full legal move validation, castling, en passant, pawn promotion, undo, and a minimax alpha-beta AI opponent with three difficulty levels (**Chill**, **Sharp**, **Master**) plus **Ask Felipe** hints.
- **Blender-to-Three.js Pipeline**: `tools/blender/build_felipe.py` rebuilds the host from coordinates traced off the reference, exports `public/models/felipe_host.glb`, and saves the master `assets/blender/felipe_world.blend`. Palette and surface finish travel with the GLB as material extras.
- **Visuals & Audio**: Soft studio lighting (warm key, cyan rim, lavender fill) with room reflections and soft shadows, subtle bloom, parabolic piece jumps with squash-and-stretch, capture particle bursts, and synthesized Web Audio sound effects.

## Rebuilding Felipe

```bash
blender --background assets/blender/felipe_world.blend --python tools/blender/build_felipe.py
```

Open `/studio.html` on the dev server to compare the model side by side with the reference (`docs/reference/felipe-reference.png`). Useful options: `?view=orbit&yaw=30&pitch=10`, `?overlay=0.5`, `?zoom=845,560,2`, and `?style=toon` for a flat ink version that makes proportion checks easy.

In the game, `?cam=Felipe` starts on the close-up camera and `?photo=1` hides the UI for screenshots. Each game deals the player White or Indigo at random (White moves first); `?side=white` or `?side=indigo` fixes it.

## Printing the set

`print/` holds print-ready STL files of the six piece shapes and the melting board, in millimetres, with notes in [print/README.md](print/README.md). Rebuild them with:

```bash
blender --background --python tools/blender/export_print.py
```

## Run Locally

```bash
npm install
npm run dev
```

## Build

```bash
npm run build
```
