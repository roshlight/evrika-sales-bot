<script setup>
import { ref, watch } from 'vue'
import { Check, Copy, KeyRound, ShieldCheck, UserRound } from '@lucide/vue'
import { date } from './display.js'

const props = defineProps({
  entries: { type: Array, required: true },
  issued: { type: Object, default: null },
  busy: Boolean,
  loading: Boolean,
})
const emit = defineEmits(['issue', 'revoke', 'dismiss'])
const accessName = ref('')
const accessRole = ref('viewer')
const revokeId = ref(null)
const tokenField = ref(null)
const copied = ref(false)
const copyHelp = ref('')

watch(() => props.issued, (issued) => {
  copied.value = false
  copyHelp.value = ''
  if (issued) accessName.value = ''
})

async function copyToken() {
  try {
    await navigator.clipboard.writeText(props.issued.token)
    copied.value = true
    copyHelp.value = ''
  } catch {
    tokenField.value?.focus()
    tokenField.value?.select()
    copyHelp.value = 'Код выделен. Скопируйте его с клавиатуры.'
  }
}

function revoke(id) {
  revokeId.value = null
  emit('revoke', id)
}
</script>

<template>
  <header class="page-header">
    <div><h1>Доступ</h1><p>Выдавайте персональные коды участникам команды.</p></div>
  </header>

  <div class="access-grid">
    <article class="panel access-issue">
      <div class="section-title">
        <div class="template-icon accent-blue"><KeyRound :size="22" aria-hidden="true" /></div>
        <div><h2>Выдать доступ</h2><p>Укажите имя и права участника.</p></div>
      </div>
      <form class="access-form" @submit.prevent="emit('issue', { name: accessName.trim(), role: accessRole })">
        <label class="field-label" for="access-name">Имя участника</label>
        <input id="access-name" v-model="accessName" required maxlength="120" placeholder="Например, руководитель смены">
        <label class="field-label" for="access-role">Роль</label>
        <select id="access-role" v-model="accessRole">
          <option value="viewer">Наблюдатель</option>
          <option value="admin">Администратор</option>
        </select>
        <p class="field-help">{{ accessRole === 'admin' ? 'Управляет экспериментами, событиями и доступом команды.' : 'Просматривает эксперименты, результаты и справочник метрик.' }}</p>
        <button type="submit" class="button button-primary" :disabled="busy || !accessName.trim()">Сгенерировать код</button>
      </form>
    </article>

    <article v-if="issued" class="panel access-issued">
      <div class="section-title">
        <div class="template-icon accent-green"><ShieldCheck :size="22" aria-hidden="true" /></div>
        <div><h2>Код для {{ issued.name }}</h2><p>Скопируйте код сейчас. Он показывается один раз.</p></div>
      </div>
      <label class="field-label" for="generated-code">Персональный код доступа</label>
      <input id="generated-code" ref="tokenField" :value="issued.token" readonly spellcheck="false" class="issued-token">
      <div class="button-row access-actions">
        <button type="button" class="button button-primary" @click="copyToken">
          <component :is="copied ? Check : Copy" :size="17" aria-hidden="true" />
          {{ copied ? 'Скопировано' : 'Копировать код' }}
        </button>
        <button type="button" class="button button-outline" @click="emit('dismiss')">Скрыть код</button>
      </div>
      <p v-if="copyHelp" class="field-help" role="status">{{ copyHelp }}</p>
    </article>
  </div>

  <section class="panel table-panel" aria-labelledby="access-list-title">
    <div class="panel-heading"><h2 id="access-list-title">Выданные доступы</h2></div>
    <div v-if="entries.length" class="table-scroll">
      <table class="access-table">
        <thead><tr><th scope="col">Участник</th><th scope="col">Роль</th><th scope="col">Выдан</th><th scope="col">Статус</th><th scope="col">Действие</th></tr></thead>
        <tbody>
          <tr v-for="entry in entries" :key="entry.id">
            <th scope="row"><UserRound :size="16" aria-hidden="true" /> {{ entry.name }}</th>
            <td>{{ entry.role === 'admin' ? 'Администратор' : 'Наблюдатель' }}</td>
            <td class="muted">{{ date(entry.created_at) }}</td>
            <td>
              <span class="status-pill" :class="entry.revoked_at ? 'status-completed' : 'status-running'">{{ entry.revoked_at ? 'Отозван' : 'Активен' }}</span>
              <small v-if="entry.revoked_at">{{ date(entry.revoked_at) }}</small>
            </td>
            <td>
              <div v-if="revokeId === entry.id" class="button-row access-revoke">
                <button type="button" class="small-button" @click="revokeId = null">Отмена</button>
                <button type="button" class="small-button danger-button" :disabled="busy" @click="revoke(entry.id)">Подтвердить</button>
              </div>
              <button v-else-if="!entry.revoked_at" type="button" class="small-button danger-button" :aria-label="'Отозвать доступ · ' + entry.name" @click="revokeId = entry.id">Отозвать</button>
              <span v-else>—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else class="empty-state access-empty" aria-live="polite">
      <div class="empty-icon"><ShieldCheck :size="24" aria-hidden="true" /></div>
      <h3>{{ loading ? 'Загружаем доступы' : 'Пока нет приглашённых участников' }}</h3>
    </div>
  </section>
</template>
