const board = document.querySelector("#board");
const boardSize = 8;

for (let rowIndex = 0; rowIndex < boardSize; rowIndex++) {
  const row = document.createElement("div");
  row.className = "row";
  row.setAttribute("role", "row");

  for (let columnIndex = 0; columnIndex < boardSize; columnIndex++) {
    const square = document.createElement("div");
    const color = (rowIndex + columnIndex) % 2 === 0 ? "light" : "dark";
    square.className = `square ${color}`;
    square.setAttribute("role", "cell");
    row.append(square);
  }

  board.append(row);
}
