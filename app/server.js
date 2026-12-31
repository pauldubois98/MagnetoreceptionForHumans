// Served as board.js by live_view.py, which does what docs/board.js does in the browser
'use strict';
window.api = async (path, body) => (await fetch(path, body === undefined ? {} : {method: 'POST', body})).json();
window.DIRECT = false;
window.STOPPED = 'live_view.py is not running';
