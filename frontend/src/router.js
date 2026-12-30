import { createRouter, createWebHistory } from 'vue-router'
import Landing from './pages/Landing.vue'
import Returns from './pages/Returns.vue'
import Downloads from './pages/Downloads.vue'
import Peers from './pages/Peers.vue'
import Funds from './pages/Funds.vue'
import Updates from './pages/Updates.vue'
import Quality from './pages/Quality.vue'
import Taxonomy from './pages/Taxonomy.vue'
import { oldLink } from './oldLink.js'

const pages = { returns: Returns, history: Returns, downloads: Downloads, peers: Peers, funds: Funds, updates: Updates, quality: Quality, taxonomy: Taxonomy }

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: Landing },
    ...Object.entries(pages).map(([name, component]) => ({ path: '/' + name, name, component })),
    { path: '/:other(.*)*', redirect: '/returns' },
  ],
  scrollBehavior: (to, from, saved) => saved || { top: 0 },
})

router.beforeEach(to => {
  const page = to.path === '/' && oldLink(to.hash)
  if (page) return { path: router.hasRoute(page) ? '/' + page : '/returns', replace: true }
})
