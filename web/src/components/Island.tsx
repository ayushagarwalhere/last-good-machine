import { memo } from 'react';

/**
 * A block of desk markup (src/desk/partials) that the desk script fills and updates by id.
 * React renders it once and never re-renders it, so the script's changes are never overwritten.
 */
export const Island = memo(
  function Island({ html, className }: { html: string; className?: string }) {
    return <div className={'island ' + (className ?? '')} dangerouslySetInnerHTML={{ __html: html }} />;
  },
  () => true,
);
