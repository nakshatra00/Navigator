<script setup>
import Icon from './Icon.vue'
import TableExport from './TableExport.vue'
import { formatDate, money, rate } from '../api.js'
import { freshness } from '../insights.js'
defineProps({ items: Array, selectable: Boolean, selected: { default: () => new Set() }, disabled: { default: () => new Set() }, loading: Boolean, compact: Boolean, asOf:String, manage: Boolean })
const emit = defineEmits(['open', 'toggle', 'remove'])
</script>
<template>
  <div class="table-scroll"><TableExport filename="funds.csv" /><table class="fund-table">
    <thead><tr><th v-if="selectable" class="check-column"><span class="sr-only">Select</span></th><th>Fund / AMC</th><th v-if="!compact">Official subcategory</th><th>Direct Growth NAV</th><th>Direct plan TER</th><th class="narrow">{{ manage ? 'Manage' : '' }}</th></tr></thead>
    <tbody :aria-busy="loading">
      <tr v-for="fund in (loading ? [] : items)" :key="fund.id" :class="{ selected: selected.has(fund.id) }">
        <td v-if="selectable" class="check-column"><input type="checkbox" :aria-label="`Select ${fund.name}`" :checked="selected.has(fund.id)" :disabled="disabled.has(fund.id)" @change="emit('toggle', fund.id)" /></td>
        <td><button type="button" class="fund-link" @click="emit('open', fund.id)">{{ fund.name }}</button><span class="table-caption">{{ fund.amc }} <span v-if="disabled.has(fund.id)" class="inline-note">· Already a member</span></span></td>
        <td v-if="!compact"><span class="category-label">{{ fund.official_subcategory || 'Not classified' }}</span></td>
        <td class="numeric"><strong>{{ money(fund.latest_nav) }}</strong><span :class="['table-caption',asOf&&freshness(fund.nav_date,asOf).state]">{{ fund.nav_date ? formatDate(fund.nav_date, true) : 'No representative available' }}<template v-if="asOf&&freshness(fund.nav_date,asOf).state==='stale'"> · {{ freshness(fund.nav_date,asOf).label }}</template></span></td>
        <td class="numeric"><strong>{{ fund.ter_conflict?'—':rate(fund.latest_ter) }}</strong><span :class="['table-caption',fund.ter_conflict?'missing':asOf&&freshness(fund.ter_date,asOf).state]">{{ fund.ter_date ? formatDate(fund.ter_date, true) : 'Not available' }}<template v-if="fund.ter_conflict"> · Conflicting disclosures</template><template v-else-if="asOf&&freshness(fund.ter_date,asOf).state==='stale'"> · {{ freshness(fund.ter_date,asOf).label }}</template></span></td>
        <td><button v-if="manage" type="button" class="text-button danger-text" :aria-label="`Remove ${fund.name} from peer set`" @click="emit('remove', fund.id)">Remove</button><button v-else type="button" class="icon-button" :aria-label="`View ${fund.name}`" @click="emit('open', fund.id)"><Icon name="chevron" :size="16" /></button></td>
      </tr>
      <tr v-if="loading||!items?.length"><td :colspan="selectable ? (compact ? 5 : 6) : (compact ? 4 : 5)" class="table-empty">{{ loading ? 'Loading funds…' : 'No funds match these filters. Try a different search.' }}</td></tr>
    </tbody>
  </table></div>
</template>
