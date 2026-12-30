import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router.js'
import './style.css'
import './workspace.css'

const app = createApp(App).use(router)
// Drawn once the address is known, so that a page opened directly does not show the home page first.
router.isReady().then(() => app.mount('#app'))
