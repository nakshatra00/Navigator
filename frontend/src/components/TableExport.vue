<script setup>
import Icon from './Icon.vue'
import { ref } from 'vue'
import { downloadTable } from '../csv.js'
const props=defineProps({filename:{type:String,default:'table.csv'}, scoped:{type:Boolean,default:false}})
const button=ref(null)
function download(){const container=props.scoped?button.value.closest('[data-csv-scope]'):button.value.parentElement;const table=container?.querySelector('table');if(table)downloadTable(table,props.filename)}
</script>
<template><button ref="button" type="button" class="table-export" title="Export the rows and columns currently shown; paginated tables export the current page." @click="download"><Icon name="download" :size="15" />Export CSV</button></template>
