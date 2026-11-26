<template>
  <div v-if="isLogin">
    <router-view />
  </div>
  <div v-else class="layout">
    <header class="topbar">
      <div class="brand">内网知识库</div>
      <nav>
        <router-link to="/">知识问答</router-link>
        <router-link to="/documents">文档管理</router-link>
        <router-link to="/models">模型配置</router-link>
        <router-link v-if="isAdmin" to="/admin">系统管理</router-link>
      </nav>
      <div class="user">
        <router-link to="/profile">{{ username }}</router-link>
        <button class="link" @click="logout">退出</button>
      </div>
    </header>
    <main><router-view /></main>
  </div>
</template>

<script setup>
import { computed, ref, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { resetRoleCheck } from './router'

const route = useRoute()
const router = useRouter()
const isLogin = computed(() => route.path === '/login' || route.path === '/register')

const isAdmin = ref(localStorage.getItem('role') === 'admin')
const username = ref(localStorage.getItem('username') || '')

function refreshIdentity() {
  isAdmin.value = localStorage.getItem('role') === 'admin'
  username.value = localStorage.getItem('username') || ''
}

// 每次路由切换后重新读取身份（登录/注册会写入 localStorage）
watch(() => route.fullPath, () => refreshIdentity())
onMounted(async () => {
  refreshIdentity()
  const token = localStorage.getItem('token')
  if (!token) return
  try {
    const res = await axios.get('/api/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    })
    localStorage.setItem('role', res.data.role)
    localStorage.setItem('username', res.data.username)
    refreshIdentity()
  } catch (e) {
    // token 失效交由路由守卫处理
  }
})

function logout() {
  localStorage.clear()
  resetRoleCheck()
  refreshIdentity()
  router.push('/login')
}
</script>
