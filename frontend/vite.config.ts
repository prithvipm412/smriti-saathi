import { defineConfig } from 'vite'; import react from '@vitejs/plugin-react';
export default defineConfig(({mode})=>({define:{'import.meta.env.VITE_E2E':JSON.stringify(mode==='e2e'?'true':'false')},plugins:[react()],server:{port:5173,proxy:{'/api':{target:'http://localhost:8000',changeOrigin:true}}},build:{outDir:'dist'}}));
