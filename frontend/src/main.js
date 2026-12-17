import { createApp } from 'vue'
import './style.css'
import './styles/shared.css'
import App from './App.vue'
import router from './router'

// ?embedded=1 时进入嵌入模式（DSH 侧栏面板用）：左侧栏改为顶部横条，把宽度让给内容
document.documentElement.classList.toggle(
  'dsh-embedded',
  new URLSearchParams(window.location.search).has('embedded')
)

createApp(App).use(router).mount('#app')
