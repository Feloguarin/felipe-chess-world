# Life is a Game: Felipe's 3D Chess World

An interactive Three.js 3D chess game hosted by a custom-sculpted 3D cartoon character based on Felipe Guarin's portfolio illustration (`Life is a Game`), complete with a melting cyan-to-magenta chessboard island and a full 32-piece designer chess set.

![Hero View](docs/screenshots/hero.png)

## Screenshots

| Felipe the Host | Melting Board & Designer Pieces |
| :---: | :---: |
| ![Felipe the Host Close-Up](docs/screenshots/felipe-host.png) | ![Melting Chessboard Close-Up](docs/screenshots/melting-board.png) |

## Features

- **3D Host (Felipe)**: Breathes, blinks naturally, tracks your hovered squares and moves with his gaze, wiggles his mustache while speaking, and reacts dynamically to captures, checks, Unicorn-Knight leaps, and checkmate.
- **Full Chess Rules & AI**: Powered by `chess.js` with full legal move validation, castling, en passant, pawn promotion, undo, and a minimax alpha-beta AI opponent with three difficulty levels (**Chill**, **Sharp**, **Master**) plus **Ask Felipe** hints.
- **Custom Blender-to-Three.js Pipeline**: Master `.blend` file in `assets/blender/felipe_world.blend` and modular vertex-color-baked `.glb` exports in `public/models/`.
- **Visuals & Audio**: Diagonal cyan-to-lavender sky shader, studio rim lighting, subtle bloom post-processing, parabolic piece jumps with squash-and-stretch, capture particle bursts, and synthesized Web Audio sound effects.

## Run Locally

```bash
npm install
npm run dev
```

## Build

```bash
npm run build
```
