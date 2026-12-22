<script setup>
import logo from '../assets/oan-logo.png'
</script>

<template>
  <span class="app-brand">
    <img :src="logo" alt="OpenAgriNet" class="logo" />
    <span class="name">{{ $tx('Ethiopia') }}</span>
  </span>
</template>
