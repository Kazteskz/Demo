/// <reference types="vitest/config" />
/** Настройки Vite (алиас @ → src, прокси /api → :8000) и Vitest. */
import { fileURLToPath, URL } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    // API_PROXY — другой адрес бэкенда: на одном ПК с рабочим приложением порт 8000 занят им
    proxy: { '/api': process.env.API_PROXY ?? 'http://127.0.0.1:8000' },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
});
