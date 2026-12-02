# Printing the chess set

Print-ready parts made from the game models by `tools/blender/export_print.py`.
All files are in millimetres. One game square is 50 mm, so the king stands 93 mm tall.

```bash
blender --background --python tools/blender/export_print.py
```

That command rebuilds every file in this folder except this README and the preview images.
`report.json` holds the measured size, volume and checks for each part.

![Pieces](preview_pieces.png)
![Assembled board](preview_board.png)

## Pieces

Recommended: resin (SLA) printing, then primer, paint and a gloss clear coat.

| File | Print | Size (mm) | Volume each | Weight pocket |
|---|---|---|---|---|
| `pieces/pawn.stl` | 16 | 29.5 × 29.5 × 52.6 | 11.4 cm³ | Ø19 × 6 |
| `pieces/rook.stl` | 4 | 33.3 × 33.3 × 59.1 | 21.9 cm³ | Ø22 × 7 |
| `pieces/knight.stl` | 4 | 33.3 × 40.4 × 69.3 | 21.7 cm³ | Ø22 × 7 |
| `pieces/bishop.stl` | 4 | 31.4 × 31.4 × 77.2 | 16.8 cm³ | Ø20 × 7 |
| `pieces/queen.stl` | 2 | 33.3 × 33.3 × 86.7 | 27.8 cm³ | Ø22 × 7 |
| `pieces/king.stl` | 2 | 37.1 × 37.1 × 92.9 | 51.5 cm³ | Ø25 × 8 |

- Half of each count is the White set, half the Indigo set. The shapes are identical; only the paint differs.
- A full set of 32 is about 580 cm³ of resin before supports.
- Each piece is one watertight solid. They are solid, not hollow: at this size that prints fine and adds heft. Hollow them in the slicer if you want to save resin.
- The pocket in the underside takes steel washers or shot set in epoxy. At least 4 mm of wall is left around it. Cover it with a felt pad.

### Two-colour files

`pieces/two-colour/<piece>_body.stl` and `<piece>_trim.stl` are the same piece split into two solids that do not overlap. They share one origin, so load both into a multi-material slicer and assign a colour to each. They are for multi-colour printing in one job; the trim is not meant to be printed on its own and glued on. The knight has no trim.

### Colours

| Part | White set | Indigo set |
|---|---|---|
| Body | `#F9F8FE` | `#594BA2` |
| Trim | `#594BA2` (rook: `#45E7E2`) | `#FA69C5` |

### What was changed from the game models

- Each piece was a stack of separate closed shells (body, rings, crown parts). They are fused into one solid.
- Decorations that hover in the game cannot be printed. A ring on the bishop and one on the king were tightened until they grip the body, and the queen's orb and the king's crown top got a hidden stem.
- Low-poly bodies were subdivided so facets do not show; real corners were kept crisp.
- Cone tips (queen spikes, knight horn and ears) taper to a point and will print slightly rounded. Under 1% of any piece's surface is thinner than 1.5 mm.

## Board

Recommended: filament (FDM) printing, then filler, paint and clear coat.

| File | Print | Size (mm) | Notes |
|---|---|---|---|
| `board/board_top_quadrant.stl` | 4 | 199.6 × 199.6 × 10.6 | 16 tiles on a backing slab; the same part fits all four corners |
| `board/board_skirt_far_left.stl` | 1 | 207 × 208 × 29 | Melting edge, one corner each |
| `board/board_skirt_far_right.stl` | 1 | 208 × 208 × 60 | |
| `board/board_skirt_near_left.stl` | 1 | 207 × 208 × 24 | |
| `board/board_skirt_near_right.stl` | 1 | 208 × 208 × 51 | |
| `board/board_foot.stl` | 4 | Ø40 × 55 | Hidden risers so the drips hang free |
| `board/board_artwork.svg` | — | 400 × 400 | The 64 tile colours, for a UV-printed play surface |
| `board/board_paint_map.svg` | — | 400 × 400 | Same, with square names and hex codes |

- "Near" and "far", "left" and "right" are from White's seat.
- The parts need a bed of at least 210 × 210 mm.
- Print the top quadrants tile-side down for a smooth playing surface. Print the skirt corners upside down (flat rim on the bed, drips pointing up) so they need no supports.
- Each top quadrant has two Ø3.2 mm × 8 mm holes in each inner face for 3 mm pins. For a stiffer board, also glue the four quadrants onto a 3 mm sheet cut to 389 × 389 mm.
- The skirt glues to the outer edge of the tiles, flush with their top. Its top rim was trimmed by 0.5 mm to make that flush.
- Glue the feet under the slab, inset from the edge. The longest drip hangs 60 mm below the playing surface and clears the table by about 6 mm.

### Board colours

The tiles fade from cyan on White's side to pink on the far side. Either paint the printed tiles from `board_paint_map.svg`, or have a sign shop UV-print `board_artwork.svg` on a 3 mm panel and use it in place of the printed top.

Skirt, by side: near `#66EBF3`, far `#FD3ABF`, left `#E08BCF`, right `#B5C0E1`.

### Orientation differs from the game

In the game, the board has a light square in White's left-hand corner, which is the wrong way round for chess. The physical board is the game board turned a quarter turn, so a1 is dark and each player has a light square at their right hand.

## Not done

- Nothing has been test-printed. Print one pawn and one king first to check size and detail.
- No supports are included; add them in the slicer.
- Pin holes and the weight pockets have no tested tolerance for a particular printer.
- The clouds, orbs, floating island and Felipe are not part of the print set.
