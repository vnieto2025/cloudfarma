<script setup>
// Marco de las pantallas sin sesión: ingreso, definir clave y registro de una droguería
defineProps({ ancho: { type: String, default: '26rem' } })
</script>

<template>
  <main class="pagina">
    <section class="panel" :style="{ '--ancho': ancho }">
      <div class="logo">
        <span class="logo-cuadro" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="22" height="22"><path d="M12 5v14M5 12h14" /></svg>
        </span>
        <span>CloudFarma</span>
      </div>
      <slot />
    </section>
  </main>
</template>

<style scoped>
.pagina {
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: 24px 16px;
  background: linear-gradient(160deg, var(--marca-oscuro) 0 38%, var(--fondo) 38%);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
  width: min(100%, var(--ancho));
  padding: 32px 28px;
  border: 1px solid var(--borde);
  border-radius: 16px;
  background: var(--superficie);
  box-shadow: 0 18px 40px rgba(15, 42, 36, 0.12);
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  font: 700 22px var(--fuente-titulo);
}

.logo-cuadro {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--menta);
  color: var(--marca-oscuro);
}

.logo-cuadro svg {
  fill: none;
  stroke: currentColor;
  stroke-width: 3;
  stroke-linecap: round;
}

.panel :deep(h1) {
  font-size: 24px;
  font-weight: 700;
}
</style>
