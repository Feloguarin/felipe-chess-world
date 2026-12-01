import { Chess, Move, PieceSymbol } from 'chess.js';

const PIECE_VALUES: Record<PieceSymbol, number> = {
  p: 100,
  n: 320,
  b: 335,
  r: 500,
  q: 900,
  k: 20000,
};

// Positional tables from White's perspective (row 0 = Rank 8, row 7 = Rank 1)
const PAWN_PST = [
  [0,  0,  0,  0,  0,  0,  0,  0],
  [50, 50, 50, 50, 50, 50, 50, 50],
  [10, 10, 20, 30, 30, 20, 10, 10],
  [5,  5, 10, 27, 27, 10,  5,  5],
  [0,  0,  0, 24, 24,  0,  0,  0],
  [5, -5,-10,  0,  0,-10, -5,  5],
  [5, 10, 10,-22,-22, 10, 10,  5],
  [0,  0,  0,  0,  0,  0,  0,  0],
];

const KNIGHT_PST = [
  [-50,-40,-30,-30,-30,-30,-40,-50],
  [-40,-20,  0,  0,  0,  0,-20,-40],
  [-30,  0, 12, 16, 16, 12,  0,-30],
  [-30,  5, 16, 22, 22, 16,  5,-30],
  [-30,  0, 16, 22, 22, 16,  0,-30],
  [-30,  5, 12, 16, 16, 12,  5,-30],
  [-40,-20,  0,  5,  5,  0,-20,-40],
  [-50,-40,-30,-30,-30,-30,-40,-50],
];

const BISHOP_PST = [
  [-20,-10,-10,-10,-10,-10,-10,-20],
  [-10,  0,  0,  0,  0,  0,  0,-10],
  [-10,  0,  8, 12, 12,  8,  0,-10],
  [-10,  5,  8, 12, 12,  8,  5,-10],
  [-10,  0, 12, 12, 12, 12,  0,-10],
  [-10, 10, 10, 10, 10, 10, 10,-10],
  [-10,  5,  0,  0,  0,  0,  5,-10],
  [-20,-10,-10,-10,-10,-10,-10,-20],
];

const CENTER_KING_END = [
  [-20,-10,-10,-10,-10,-10,-10,-20],
  [-10,  0,  0,  0,  0,  0,  0,-10],
  [-10,  0,  8,  8,  8,  8,  0,-10],
  [-10,  0,  8, 14, 14,  8,  0,-10],
  [-10,  0,  8, 14, 14,  8,  0,-10],
  [-10,  0,  8,  8,  8,  8,  0,-10],
  [-10,  0,  0,  0,  0,  0,  0,-10],
  [-20,-10,-10,-10,-10,-10,-10,-20],
];

function evaluateBoard(game: Chess): number {
  if (game.isCheckmate()) {
    return game.turn() === 'w' ? -99999 : 99999;
  }
  if (game.isDraw()) return 0;

  const board = game.board();
  let score = 0;

  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const sq = board[r][c];
      if (!sq) continue;
      let val = PIECE_VALUES[sq.type];
      const row = sq.color === 'w' ? r : 7 - r;

      if (sq.type === 'p') val += PAWN_PST[row][c];
      else if (sq.type === 'n') val += KNIGHT_PST[row][c];
      else if (sq.type === 'b') val += BISHOP_PST[row][c];
      else if (sq.type === 'q') val += CENTER_KING_END[row][c] * 0.6;

      score += sq.color === 'w' ? val : -val;
    }
  }
  return score;
}

function orderMoves(moves: Move[]): Move[] {
  return moves.sort((a, b) => {
    const scoreA = (a.captured ? PIECE_VALUES[a.captured] * 10 : 0) + (a.promotion ? 800 : 0) + (a.san.includes('+') ? 40 : 0);
    const scoreB = (b.captured ? PIECE_VALUES[b.captured] * 10 : 0) + (b.promotion ? 800 : 0) + (b.san.includes('+') ? 40 : 0);
    return scoreB - scoreA;
  });
}

function minimax(game: Chess, depth: number, alpha: number, beta: number, maximizingWhite: boolean): number {
  if (depth === 0 || game.isGameOver()) {
    const base = evaluateBoard(game);
    // Prefer faster checkmates
    if (base > 90000) return base + depth * 10;
    if (base < -90000) return base - depth * 10;
    return base;
  }

  const moves = orderMoves(game.moves({ verbose: true }));
  if (maximizingWhite) {
    let best = -Infinity;
    for (const m of moves) {
      game.move(m);
      const val = minimax(game, depth - 1, alpha, beta, false);
      game.undo();
      best = Math.max(best, val);
      alpha = Math.max(alpha, val);
      if (beta <= alpha) break;
    }
    return best;
  } else {
    let best = Infinity;
    for (const m of moves) {
      game.move(m);
      const val = minimax(game, depth - 1, alpha, beta, true);
      game.undo();
      best = Math.min(best, val);
      beta = Math.min(beta, val);
      if (beta <= alpha) break;
    }
    return best;
  }
}

/**
 * Picks Felipe's AI move (Black = 'b', Porcelain White pieces on Rank 7-8)
 * or computes a smart hint for the player (White = 'w', Indigo pieces on Rank 1-2).
 */
export function chooseBestMove(game: Chess, difficulty: 1 | 2 | 3, forPlayerHint = false): Move | null {
  const moves = orderMoves(game.moves({ verbose: true }));
  if (moves.length === 0) return null;

  const maximizingWhite = forPlayerHint ? game.turn() === 'w' : false;
  const searchDepth = forPlayerHint ? 2 : difficulty;

  let bestMoves: Move[] = [];
  let bestScore = maximizingWhite ? -Infinity : Infinity;

  for (const m of moves) {
    game.move(m);
    const val = minimax(game, searchDepth - 1, -Infinity, Infinity, !maximizingWhite);
    game.undo();

    // Add gentle human personality jitter at Chill difficulty
    const jitter = !forPlayerHint && difficulty === 1 ? (Math.random() - 0.5) * 45 : 0;
    const score = val + jitter;

    if (maximizingWhite) {
      if (score > bestScore + 1e-6) {
        bestScore = score;
        bestMoves = [m];
      } else if (Math.abs(score - bestScore) <= 1e-6) {
        bestMoves.push(m);
      }
    } else {
      if (score < bestScore - 1e-6) {
        bestScore = score;
        bestMoves = [m];
      } else if (Math.abs(score - bestScore) <= 1e-6) {
        bestMoves.push(m);
      }
    }
  }

  return bestMoves[Math.floor(Math.random() * bestMoves.length)] ?? moves[0];
}
