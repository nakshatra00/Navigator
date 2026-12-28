<script setup>
import { formatDate } from '../api.js'
import { isOwn, planOf } from '../fundList.js'
import { freshness } from '../insights.js'
const props=defineProps({ items: Array, selectable: Boolean, selected: { default: () => new Set() }, disabled: { default: () => new Set() }, loading: Boolean, compact: Boolean, asOf:String, manage: Boolean, empty: { type: String, default: 'No funds match. Try fewer words or another filter.' } })
const emit = defineEmits(['open', 'toggle', 'remove'])
const nav=v=>v==null||v===''?'—':Number(v).toLocaleString('en-IN',{minimumFractionDigits:4,maximumFractionDigits:4})
const ter=f=>f.ter_conflict||f.latest_ter==null||f.latest_ter===''?'—':`${Number(f.latest_ter).toFixed(2)}%`
const old=date=>date&&props.asOf&&freshness(date,props.asOf).state==='stale'
const age=date=>old(date)?freshness(date,props.asOf).label:undefined
</script>
<template>
  <div class="grid-scroll"><table class="grid">
    <thead><tr><th v-if="selectable"><span class="sr-only">Select</span></th><th>Fund</th><th>AMFI code</th><th>Plan</th><template v-if="!compact"><th class="house">Fund house</th><th class="kind">Official subcategory</th></template><th class="n">NAV</th><th>NAV date</th><th class="n">TER</th><th>TER date</th><th v-if="manage"><span class="sr-only">Change</span></th></tr></thead>
    <tbody :aria-busy="loading">
      <tr v-for="fund in (loading ? [] : items)" :key="fund.id" :class="{ selected: selected.has(fund.id), mine: isOwn(fund.name) }">
        <td v-if="selectable"><input type="checkbox" :aria-label="`Select ${fund.name}`" :checked="selected.has(fund.id)" :disabled="disabled.has(fund.id)" @change="emit('toggle', fund.id)" /></td>
        <td><button type="button" :title="`${fund.name} · ${fund.amc} · ${fund.official_subcategory || 'Not classified'}`" class="name" @click="emit('open', fund.id)">{{ fund.name }}</button><small v-if="disabled.has(fund.id)"> Already in the set</small></td>
        <td>{{ fund.amfi_code || '—' }}</td><td :class="/^(Direct|ETF)/.test(planOf(fund))?'soft':'late'" :title="fund.amfi_name?`AMFI’s name: ${fund.amfi_name}`:undefined">{{ planOf(fund) }}</td>
        <template v-if="!compact"><td class="soft house">{{ fund.amc }}</td><td class="soft kind">{{ fund.official_subcategory || 'Not classified' }}</td></template>
        <td class="n">{{ nav(fund.latest_nav) }}</td><td :class="old(fund.nav_date)?'late':'soft'" :title="age(fund.nav_date)">{{ formatDate(fund.nav_date) }}</td>
        <td class="n" :title="fund.ter_conflict?'AMFI published two different values':fund.latest_ter?`${fund.latest_ter}% as published`:undefined">{{ ter(fund) }}</td><td :class="fund.ter_conflict||old(fund.ter_date)?'late':'soft'" :title="age(fund.ter_date)">{{ fund.ter_conflict?'Two values published':formatDate(fund.ter_date) }}</td>
        <td v-if="manage" class="n"><button type="button" class="row-action" :aria-label="`Remove ${fund.name} from peer set`" @click="emit('remove', fund.id)">Remove</button></td>
      </tr>
      <tr v-if="loading||!items?.length"><td colspan="11" class="nothing">{{ loading ? 'Loading funds…' : empty }}</td></tr>
    </tbody>
  </table></div>
</template>
