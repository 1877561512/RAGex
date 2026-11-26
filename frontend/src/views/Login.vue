<template>
  <div class="login-page">
    <form class="login-card" @submit.prevent="submit">
      <h1>内网知识库</h1>
      <p class="subtitle">请使用公司内网账号登录</p>
      <label>用户名</label>
      <input v-model="username" required autocomplete="username" />
      <label>密码</label>
      <input v-model="password" type="password" required autocomplete="current-password" />
      <p v-if="error" class="error">{{ error }}</p>
      <button class="primary" type="submit" :disabled="loading">{{ loading ? '登录中...' : '登录' }}</button>
      <p class="switch">没有账号？<router-link to="/register">立即注册</router-link></p>
    </form>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { resetRoleCheck } from '../router'
import api from '../api'

const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)

async function submit() {
  error.value = ''
  loading.value = true
  try {
    localStorage.removeItem('token')
    const data = await api.post('/auth/login', {
      username: username.value,
      password: password.value,
    })
    localStorage.setItem('token', data.access_token)
    const me = await api.get('/auth/me')
    localStorage.setItem('role', me.role)
    localStorage.setItem('username', me.username)
    resetRoleCheck()
    router.push('/')
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>
