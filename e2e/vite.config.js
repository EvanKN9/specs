import config from '../vite.config.js'

export default {
  ...config,
  server: {
    ...config.server,
    proxy: { '/api': `http://127.0.0.1:${process.env.E2E_BACKEND_PORT || '8000'}` },
  },
}
