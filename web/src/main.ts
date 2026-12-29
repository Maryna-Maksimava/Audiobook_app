import { createApp } from 'vue'
// fonts are bundled (no request to Google): Inter and Literata, Latin and Cyrillic, OFL
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/literata/400.css'
import '@fontsource/literata/600.css'
import './styles.css'
import App from './App.vue'
import { onSignedOut } from './api'
import { router } from './router'

// the server refused the session (it ended, or was closed elsewhere): back to sign-in, then to this screen
onSignedOut(() => {
  const here = router.currentRoute.value
  if (here.path !== '/signin') router.replace({ path: '/signin', query: { next: here.fullPath } })
})

createApp(App).use(router).mount('#app')
