const board = document.querySelector("#board");
const turnStatus = document.querySelector("#turn-status");
const restartButton = document.querySelector("#restart");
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
const squares = [];
let selection = null;
let currentSide = "white";

function restartGame() {
  selection?.square.classList.remove("selected");
  selection = null;
  currentSide = "white";
  turnStatus.textContent = "White’s turn";

  for (let rowIndex = 0; rowIndex < boardSize; rowIndex++) {
    const rank = boardSize - rowIndex;
    const side = rank >= 7 ? "black" : "white";

    for (let columnIndex = 0; columnIndex < boardSize; columnIndex++) {
      const square = squares[rowIndex][columnIndex];
      const coordinate = `${files[columnIndex]}${rank}`;
      const pieceType = startingRanks[rowIndex][columnIndex];
      square.replaceChildren();
      square.setAttribute("aria-label", coordinate);

      if (pieceType) {
        const piece = document.createElement("span");
        piece.className = `piece ${side}`;
        piece.dataset.side = side;
        piece.dataset.type = pieceType;
        piece.dataset.description = `${side} ${pieceType}`;
        piece.setAttribute("aria-hidden", "true");
        piece.textContent = pieceSymbols[pieceType];
        square.append(piece);
        square.setAttribute("aria-label", `${coordinate}, ${piece.dataset.description}`);
      }
    }
  }
}

function pathIsClear(from, rowIndex, columnIndex) {
  const rowStep = Math.sign(rowIndex - from.rowIndex);
  const columnStep = Math.sign(columnIndex - from.columnIndex);
  let row = from.rowIndex + rowStep;
  let column = from.columnIndex + columnStep;

  while (row !== rowIndex || column !== columnIndex) {
    if (squares[row][column].firstElementChild) {
      return false;
    }
    row += rowStep;
    column += columnStep;
  }
  return true;
}

function isLegalMove(from, rowIndex, columnIndex, target) {
  const { side, type } = from.piece.dataset;
  if (target?.dataset.side === side) {
    return false;
  }

  const rowDelta = rowIndex - from.rowIndex;
  const rows = Math.abs(rowDelta);
  const columns = Math.abs(columnIndex - from.columnIndex);
  const diagonal = rows === columns;
  const straight = rows === 0 || columns === 0;

  switch (type) {
    case "pawn": {
      const direction = side === "white" ? -1 : 1;
      const startingRow = side === "white" ? boardSize - 2 : 1;
      if (target) {
        return rowDelta === direction && columns === 1;
      }
      return columns === 0 && (rowDelta === direction ||
        (from.rowIndex === startingRow && rowDelta === 2 * direction &&
          pathIsClear(from, rowIndex, columnIndex)));
    }
    case "knight":
      return rows * columns === 2;
    case "king":
      return Math.max(rows, columns) === 1;
    case "bishop":
      return diagonal && pathIsClear(from, rowIndex, columnIndex);
    case "rook":
      return straight && pathIsClear(from, rowIndex, columnIndex);
    case "queen":
      return (straight || diagonal) && pathIsClear(from, rowIndex, columnIndex);
    default:
      return false;
  }
}

for (let rowIndex = 0; rowIndex < boardSize; rowIndex++) {
  squares[rowIndex] = [];
  const row = document.createElement("div");
  row.className = "row";
  row.setAttribute("role", "row");
  const rank = boardSize - rowIndex;

  for (let columnIndex = 0; columnIndex < boardSize; columnIndex++) {
    const square = document.createElement("div");
    squares[rowIndex][columnIndex] = square;
    const color = (rowIndex + columnIndex) % 2 === 0 ? "light" : "dark";
    square.className = `square ${color}`;
    square.setAttribute("role", "cell");
    const coordinate = `${files[columnIndex]}${rank}`;

    square.addEventListener("click", () => {
      const piece = square.firstElementChild;
      if (!selection) {
        if (piece?.dataset.side === currentSide) {
          selection = { square, coordinate, piece, rowIndex, columnIndex };
          square.classList.add("selected");
        }
        return;
      }

      if (square !== selection.square) {
        if (!isLegalMove(selection, rowIndex, columnIndex, piece)) {
          return;
        }
        piece?.remove();
        square.append(selection.piece);
        square.setAttribute("aria-label", `${coordinate}, ${selection.piece.dataset.description}`);
        selection.square.setAttribute("aria-label", selection.coordinate);
        currentSide = currentSide === "white" ? "black" : "white";
        turnStatus.textContent = currentSide === "white" ? "White’s turn" : "Black’s turn";
      }
      selection.square.classList.remove("selected");
      selection = null;
    });

    row.append(square);
  }

  board.append(row);
}

restartButton.addEventListener("click", restartGame);
restartGame();
