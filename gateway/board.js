// Fills every element with a data-board="<game>" attribute with that game's leaderboard.
async function refreshBoards() {
  for (const element of document.querySelectorAll('[data-board]')) {
    let data;
    try {
      data = await api('/leaderboard/' + element.dataset.board);
    } catch (error) {
      element.textContent = error.message;
      continue;
    }
    const columns = Object.entries(data.columns);
    const cell = (tag, text) => {
      const item = document.createElement(tag);
      item.textContent = text;
      return item;
    };
    const row = (entry, mine) => {
      const line = document.createElement('tr');
      if (mine) line.style.fontWeight = 'bold';
      line.append(cell('td', entry.rank), cell('td', entry.username), cell('td', entry.game_id),
        ...columns.map(([key]) => cell('td', entry[key])));
      return line;
    };
    const table = document.createElement('table');
    const head = document.createElement('tr');
    head.append(...['Rank', 'Player', 'Game ID', ...columns.map(([, label]) => label)].map(text => cell('th', text)));
    table.append(head);
    const you = data.you && data.you.game_id;
    table.append(...data.top.map(entry => row(entry, entry.game_id === you)));
    const parts = [cell('p', data.rule), data.top.length ? table : cell('p', 'No finished games yet.')];
    if (data.you && !data.top.some(entry => entry.game_id === you)) {
      parts.push(cell('p', 'Your rank: ' + data.you.rank + ' (' + columns.map(([key, label]) => label + ' ' + data.you[key]).join(', ') + ')'));
    } else if (!data.you) {
      parts.push(cell('p', 'Finish a game to join this board.'));
    }
    element.replaceChildren(...parts);
  }
}
