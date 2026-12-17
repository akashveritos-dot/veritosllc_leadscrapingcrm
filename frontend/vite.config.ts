import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import stylex from '@stylexjs/unplugin';

export default defineConfig({
  plugins: [stylex.vite(), react()],
  server: {port: 5173, proxy: {'/api': 'http://127.0.0.1:8000'}},
});
