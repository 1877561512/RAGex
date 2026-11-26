import { createRouter, createWebHistory } from 'vue-router'
import axios from 'axios'
import Login from '../views/Login.vue'
import Register from '../views/Register.vue'
import Chat from '../views/Chat.vue'
import Documents from '../views/Documents.vue'
import Models from '../views/Models.vue'
import Profile from '../views/Profile.vue'
import Admin from '../views/Admin.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: Login },
    { path: '/register', component: Register },
    { path: '/', component: Chat, meta: { auth: true } },
    { path: '/documents', component: Documents, meta: { auth: true } },
    { path: '/models', component: Models, meta: { auth: true } },
    { path: '/profile', component: Profile, meta: { auth: true } },
    { path: '/admin', component: Admin, meta: { auth: true, admin: true } },
  ],
})

export function resetRoleCheck() {
  // 保留函数以兼容登录/注册页调用；身份现在每次进入管理页都实时校验
}

async function fetchRole() {
  const token = localStorage.getItem('token')
  if (!token) return null
  try {
    const res = await axios.get('/api/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    })
    localStorage.setItem('role', res.data.role)
    localStorage.setItem('username', res.data.username)
    return res.data.role
  } catch (e) {
    localStorage.clear()
    return null
  }
}

router.beforeEach(async (to) => {
  const token = localStorage.getItem('token')
  if (to.meta.auth && !token) return '/login'

  if (to.meta.admin) {
    const role = await fetchRole()
    if (role !== 'admin') return '/'
  }

  if ((to.path === '/login' || to.path === '/register') && token) return '/'
})

export default router
