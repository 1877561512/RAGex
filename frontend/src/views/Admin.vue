<template>
  <div class="page">
    <h2>系统管理</h2>
    <p class="hint">仅管理员可访问。普通用户无法看到此页面。</p>

    <div class="stats">
      <div class="stat"><b>{{ stats.documents || 0 }}</b><span>文档总数</span></div>
      <div class="stat"><b>{{ stats.ready_documents || 0 }}</b><span>已入库</span></div>
      <div class="stat"><b>{{ stats.chunks || 0 }}</b><span>分块数</span></div>
      <div class="stat"><b>{{ stats.vectors ?? 0 }}</b><span>向量数</span></div>
      <div class="stat"><b>{{ stats.users || 0 }}</b><span>用户数</span></div>
    </div>

    <section>
      <h3>检索参数</h3>
      <p class="hint">
        top_k 保存后立即影响问答；chunk_size 和 chunk_overlap 保存后，需要点击“重建全部索引”才会对已有文档生效。
      </p>
      <div class="config-row" v-for="(cfg, key) in configs" :key="key">
        <span>{{ cfg.description || key }}</span>
        <input v-model.number="configs[key].value" type="number" min="1" />
        <button class="primary" @click="saveConfig(key)">保存</button>
      </div>
      <button class="primary" @click="reindex">重建全部索引</button>
      <span v-if="msg" class="message">{{ msg }}</span>
    </section>

    <section>
      <h3>向量库维护</h3>
      <p class="hint">
        当前后端：{{ vectorStatus.backend || stats.vector_backend || '-' }}
        <span v-if="vectorStatus.collection">｜集合：{{ vectorStatus.collection }}</span>
        <span v-if="vectorStatus.vector_count !== undefined">｜向量数：{{ vectorStatus.vector_count }}</span>
        <span v-if="vectorStatus.missing_count !== undefined">｜缺失：{{ vectorStatus.missing_count }}</span>
        <span v-if="vectorStatus.orphan_count !== undefined">｜孤儿：{{ vectorStatus.orphan_count }}</span>
      </p>
      <button class="link" @click="checkVectors">检查一致性</button>
      <button class="primary" @click="repairVectors">修复向量库</button>
      <span v-if="vectorMsg" class="message">{{ vectorMsg }}</span>
    </section>

    <section>
      <h3>用户管理</h3>
      <table class="doc-table">
        <thead><tr><th>用户名</th><th>角色</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="u in users" :key="u.id">
            <td>{{ u.username }}<span v-if="u.id === myId" class="self-tag">当前账号</span></td>
            <td>{{ u.role }}</td>
            <td>{{ u.disabled ? '已禁用' : '正常' }}</td>
            <td>
              <button class="link" @click="openEditUser(u)">修改</button>
              <template v-if="u.id !== myId">
                <button class="link" @click="toggle(u)">{{ u.disabled ? '启用' : '禁用' }}</button>
                <button class="link danger" @click="removeUser(u)">删除</button>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
      <div class="create-user">
        <input v-model="newUsername" placeholder="用户名" />
        <input v-model="newPassword" type="password" placeholder="密码" />
        <select v-model="newRole"><option value="user">普通用户</option><option value="admin">管理员</option></select>
        <button class="primary" @click="createUser">创建用户</button>
      </div>
    </section>

    <section>
      <div class="logs-head">
        <h3>操作日志（共 {{ logData.total || 0 }} 条）</h3>
        <button class="link danger" @click="clearLogs">清空全部日志</button>
      </div>
      <table class="doc-table">
        <thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>对象</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="log in logData.items" :key="log.id">
            <td>{{ formatTime(log.created_at) }}</td>
            <td>{{ log.user_name || '未知用户' }}</td>
            <td>{{ log.action }}</td>
            <td>{{ log.target }}</td>
            <td><button class="link danger" @click="deleteLog(log)">删除</button></td>
          </tr>
          <tr v-if="!logData.items || !logData.items.length"><td colspan="5" class="hint">暂无日志</td></tr>
        </tbody>
      </table>
      <div class="pagination" v-if="logData.pages > 1">
        <button class="link" :disabled="logPage <= 1" @click="goPage(logPage - 1)">上一页</button>
        <span>第 {{ logPage }} / {{ logData.pages }} 页</span>
        <button class="link" :disabled="logPage >= logData.pages" @click="goPage(logPage + 1)">下一页</button>
      </div>
    </section>

    <div v-if="showUserForm" class="modal-mask" @click.self="showUserForm = false">
      <div class="modal">
        <h3>修改用户</h3>
        <div class="form-grid">
          <label>用户名</label>
          <input v-model="userForm.username" />
          <label>新密码</label>
          <input v-model="userForm.password" type="password" placeholder="不填则不修改" />
          <label>角色</label>
          <select v-model="userForm.role">
            <option value="user">普通用户</option>
            <option value="admin">管理员</option>
          </select>
        </div>
        <p v-if="userMsg" class="message error">{{ userMsg }}</p>
        <div class="modal-footer">
          <button class="link" @click="showUserForm = false">取消</button>
          <button class="primary" @click="saveUser">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api'

const stats = ref({})
const configs = ref({})
const vectorStatus = ref({})
const vectorMsg = ref('')
const users = ref([])
const logData = ref({ items: [], total: 0, page: 1, pages: 1 })
const logPage = ref(1)
const msg = ref('')
const newUsername = ref('')
const newPassword = ref('')
const newRole = ref('user')
const showUserForm = ref(false)
const editingUserId = ref(null)
const userForm = ref({ username: '', password: '', role: 'user' })
const userMsg = ref('')

const myId = ref(Number(localStorage.getItem('myId')) || 0)

async function load() {
  const me = await api.get('/auth/me')
  localStorage.setItem('myId', me.id)
  myId.value = me.id
  stats.value = await api.get('/admin/stats')
  configs.value = await api.get('/admin/configs')
  await checkVectors(false)
  users.value = await api.get('/users')
  await loadLogs()
}
async function loadLogs() {
  logData.value = await api.get('/admin/logs', { params: { page: logPage.value, page_size: 10 } })
}
function goPage(p) {
  logPage.value = p
  loadLogs()
}
onMounted(load)

async function saveConfig(key) {
  await api.put('/admin/configs', { key, value: configs.value[key].value })
  msg.value = `${key} 已保存`
}
async function reindex() {
  const res = await api.post('/admin/reindex')
  msg.value = `已排队 ${res.queued} 篇文档`
}
async function checkVectors(showMessage = true) {
  try {
    vectorStatus.value = await api.get('/admin/vector-status')
    if (showMessage) vectorMsg.value = '向量库检查完成'
  } catch (e) {
    vectorMsg.value = e.message
  }
}
async function repairVectors() {
  if (!confirm('确认检查并修复向量库？将补齐缺失向量并清理孤儿向量。')) return
  try {
    const res = await api.post('/admin/vector-repair')
    vectorMsg.value = `已修复 ${res.repaired || 0} 条，清理 ${res.orphan_deleted || 0} 条`
    await checkVectors(false)
    stats.value = await api.get('/admin/stats')
  } catch (e) {
    vectorMsg.value = e.message
  }
}
async function toggle(u) {
  if (u.id === myId.value) return
  await api.put(`/users/${u.id}/toggle`)
  load()
}
async function createUser() {
  if (!newUsername.value || !newPassword.value) return
  await api.post('/users', { username: newUsername.value, password: newPassword.value, role: newRole.value })
  newUsername.value = ''
  newPassword.value = ''
  load()
}
function openEditUser(u) {
  editingUserId.value = u.id
  userForm.value = { username: u.username, password: '', role: u.role }
  userMsg.value = ''
  showUserForm.value = true
}
async function saveUser() {
  userMsg.value = ''
  try {
    await api.put(`/users/${editingUserId.value}`, userForm.value)
    showUserForm.value = false
    load()
  } catch (e) {
    userMsg.value = e.message
  }
}
async function removeUser(u) {
  if (!confirm(`确认删除用户「${u.username}」？该用户上传的文档会保留但标记为未知上传者。`)) return
  try {
    await api.delete(`/users/${u.id}`)
    load()
  } catch (e) {
    msg.value = e.message
  }
}
async function deleteLog(log) {
  if (!confirm('确认删除这条日志？')) return
  await api.delete(`/admin/logs/${log.id}`)
  loadLogs()
}
async function clearLogs() {
  if (!confirm('确认清空全部操作日志？此操作不可恢复。')) return
  await api.delete('/admin/logs')
  logPage.value = 1
  loadLogs()
}
function formatTime(t) {
  return t ? new Date(t).toLocaleString('zh-CN') : ''
}
</script>
