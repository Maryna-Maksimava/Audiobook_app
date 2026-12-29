import { createRouter, createWebHistory } from 'vue-router'
import { accessToken, session } from './auth'
import LibraryView from './views/LibraryView.vue'

// One route per screen of the design canvas (docs/web-api.md §2). The gateway answers every path that is
// not /api/... with index.html, so these URLs can be reloaded and bookmarked.
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/signin', component: () => import('./views/SignInView.vue'), meta: { title: 'Вход', public: true } },
    { path: '/', component: LibraryView, meta: { title: 'Мои книги' } },
    { path: '/new', component: () => import('./views/UploadView.vue'), meta: { title: 'Новая книга' } },
    { path: '/books/:id/setup', component: () => import('./views/SetupView.vue'), props: true, meta: { title: 'Новая книга' } },
    { path: '/books/:id/progress', component: () => import('./views/ProgressView.vue'), props: true, meta: { title: 'Подготовка' } },
    { path: '/books/:id/failed', component: () => import('./views/FailedView.vue'), props: true, meta: { title: 'Не удалось' } },
    { path: '/books/:id', component: () => import('./views/PlayerView.vue'), props: true, meta: { title: 'Плеер' } },
    { path: '/about', component: () => import('./views/AboutView.vue'), meta: { title: 'О проекте', public: true } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

// Every screen but sign-in and About needs a session (S5). On the first visit after a reload the refresh
// cookie gives a new access token; without one the user goes to sign-in and comes back afterwards.
router.beforeEach(async (to) => {
  if (!session.user) {
    try { await accessToken() } catch { /* server unreachable: the screen shows its own error */ return true }
  }
  if (to.path === '/signin' && session.user) return '/'
  if (to.meta.public || session.user) return true
  return { path: '/signin', query: to.fullPath === '/' ? {} : { next: to.fullPath } }
})

router.afterEach((to) => {
  document.title = `${to.meta.title ?? ''} · Аудиокниги`
})
