import { createRouter, createWebHistory } from 'vue-router'
import LibraryView from './views/LibraryView.vue'

// One route per screen of the design canvas (docs/web-api.md §2). The gateway answers every path that is
// not /api/... with index.html, so these URLs can be reloaded and bookmarked.
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: LibraryView, meta: { title: 'Мои книги' } },
    { path: '/new', component: () => import('./views/UploadView.vue'), meta: { title: 'Новая книга' } },
    { path: '/books/:id/setup', component: () => import('./views/SetupView.vue'), props: true, meta: { title: 'Новая книга' } },
    { path: '/books/:id/progress', component: () => import('./views/ProgressView.vue'), props: true, meta: { title: 'Подготовка' } },
    { path: '/books/:id/failed', component: () => import('./views/FailedView.vue'), props: true, meta: { title: 'Не удалось' } },
    { path: '/books/:id', component: () => import('./views/PlayerView.vue'), props: true, meta: { title: 'Плеер' } },
    { path: '/about', component: () => import('./views/AboutView.vue'), meta: { title: 'О проекте' } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = `${to.meta.title ?? ''} · Аудиокниги`
})
