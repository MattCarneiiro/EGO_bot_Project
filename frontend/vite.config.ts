import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // O frontend chama /api/... e o Vite repassa para o backend.
    // Nenhuma URL de backend fica espalhada pelo código.
    proxy: { '/api': 'http://localhost:8000' },
  },
})
