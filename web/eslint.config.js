import js from '@eslint/js';
import tseslint from 'typescript-eslint';
import reactHooks from 'eslint-plugin-react-hooks';

export default tseslint.config(
  { ignores: ['node_modules', 'src/desk/desk.js'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['src/**/*.{ts,tsx}'],
    plugins: { 'react-hooks': reactHooks },
    rules: { ...reactHooks.configs.recommended.rules },
  },
  {
    files: ['art-src/**/*.mjs', 'scripts/**/*.mjs', 'src/desk/stitch-dom.js'],
    languageOptions: { globals: { URL: 'readonly', process: 'readonly', console: 'readonly', window: 'readonly', document: 'readonly', matchMedia: 'readonly' } },
  },
);
