const board = document.querySelector("#board");
const boardSize = 8;
const files = "abcdefgh";
const backRank = ["rook", "knight", "bishop", "queen", "king", "bishop", "knight", "rook"];
const pawnRank = Array(boardSize).fill("pawn");
const pieceSymbols = {
  rook: "♜",
  knight: "♞",
  bishop: "♝",
  queen: "♛",
  king: "♚",
  pawn: "♟\uFE0E",
};
const startingRanks = [backRank, pawnRank, [], [], [], [], pawnRank, backRank];

for (let rowIndex = 0; rowIndex < boardSize; rowIndex++) {
  const row = document.createElement("div");
  row.className = "row";
  row.setAttribute("role", "row");
  const rank = boardSize - rowIndex;
  const side = rank >= 7 ? "black" : "white";

  for (let columnIndex = 0; columnIndex < boardSize; columnIndex++) {
    const square = document.createElement("div");
    const color = (rowIndex + columnIndex) % 2 === 0 ? "light" : "dark";
    square.className = `square ${color}`;
    square.setAttribute("role", "cell");
    const coordinate = `${files[columnIndex]}${rank}`;
    const pieceType = startingRanks[rowIndex][columnIndex];
    square.setAttribute("aria-label", pieceType ? `${coordinate}, ${side} ${pieceType}` : coordinate);

    if (pieceType) {
      const piece = document.createElement("span");
      piece.className = `piece ${side}`;
      piece.setAttribute("aria-hidden", "true");
      piece.textContent = pieceSymbols[pieceType];
      square.append(piece);
    }

    row.append(square);
  }

  board.append(row);
}
