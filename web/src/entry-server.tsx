// Build-time only: renders the page to HTML so the static files carry the real text and every id
// the desk script needs. Nothing renders on a server at request time.
import { StrictMode } from 'react';
import { renderToString } from 'react-dom/server';
import { App } from './App';

export function render() {
  return renderToString(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
