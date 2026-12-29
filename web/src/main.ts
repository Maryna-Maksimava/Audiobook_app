import { createApp } from 'vue'
// fonts are bundled (no request to Google): Inter and Literata, Latin and Cyrillic, OFL
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/literata/400.css'
import '@fontsource/literata/600.css'
import './styles.css'
import App from './App.vue'
import { router } from './router'

createApp(App).use(router).mount('#app')
