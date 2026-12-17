/// <reference types="vitest/config" />
import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import stylex from '@stylexjs/unplugin';

export default defineConfig({
  plugins: [stylex.vite(), react()],
  test: {include: ['src/**/*.test.ts']},
  server: {port: Number(process.env.WEB_PORT ?? 5173), proxy: {'/api': process.env.API_TARGET ?? 'http://127.0.0.1:8000'}},
});
