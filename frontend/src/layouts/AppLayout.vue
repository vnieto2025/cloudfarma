<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { MENU, itemVisible } from '@/utils/menu'
import { mediaUrl } from '@/services/api'

// Menú lateral de 248 px y área de contenido (docs/08-navegacion.md)
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const abierto = ref(false)

const grupos = computed(() => MENU.map((grupo) => ({
  ...grupo,
  items: grupo.items.filter((item) => itemVisible(item, auth, router)),
})).filter((grupo) => grupo.items.length))

// Canal de soporte (WhatsApp o correo) definido al desplegar; mientras no exista, abre el estado del servicio
const soporte = import.meta.env.VITE_SOPORTE_URL || '/estado'
const sede = computed(() => auth.usuario?.sedes?.[0]?.nombre || 'Sin sede asignada')

watch(() => route.fullPath, () => { abierto.value = false })

// Con teclado: el primer Tab ofrece saltar el menú e ir directo al contenido de la pantalla
const contenido = ref(null)
function saltar() {
  contenido.value?.focus()
}

async function salir() {
  await auth.salir()
  router.replace({ name: 'ingresar' })
}
</script>

<template>
  <div class="app" :class="{ 'menu-abierto': abierto }">
    <a class="saltar" href="#contenido" @click.prevent="saltar">Saltar al contenido</a>
    <header class="barra-movil">
      <button class="hamburguesa" type="button" :aria-expanded="abierto" aria-controls="menu-lateral" aria-label="Abrir menú"
              @click="abierto = !abierto">
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
      </button>
      <span class="logo-texto">CloudFarma</span>
    </header>

    <nav id="menu-lateral" class="menu" aria-label="Menú principal">
      <RouterLink :to="{ name: 'tablero' }" class="logo">
        <span class="logo-cuadro" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="20" height="20"><path d="M12 5v14M5 12h14" /></svg>
        </span>
        <span class="logo-texto">CloudFarma</span>
      </RouterLink>

      <div class="selector">
        <img v-if="auth.usuario?.empresa?.logo_url" :src="mediaUrl(auth.usuario.empresa.logo_url)" alt="" class="logo-empresa">
        <strong>{{ auth.usuario?.empresa?.nombre }}</strong>
        <span>{{ sede }}</span>
      </div>

      <div class="grupos">
        <section v-for="grupo in grupos" :key="grupo.grupo" class="grupo">
          <h2>{{ grupo.grupo }}</h2>
          <RouterLink v-for="item in grupo.items" :key="item.ruta" :to="{ name: item.ruta }" class="item"
                      :active-class="item.ruta === 'tablero' ? '' : 'activo'" exact-active-class="activo">{{ item.nombre }}</RouterLink>
        </section>
      </div>

      <div class="pie">
        <div class="cuenta">
          <RouterLink :to="{ name: 'cuenta' }" class="nombre" title="Mi cuenta">{{ auth.usuario?.nombre }}</RouterLink>
          <button class="salir" type="button" @click="salir">Salir</button>
        </div>
        <a class="soporte" :href="soporte" target="_blank" rel="noopener">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
          </svg>
          Hablar con soporte
        </a>
      </div>
    </nav>
    <div v-if="abierto" class="velo" aria-hidden="true" @click="abierto = false" />

    <main id="contenido" ref="contenido" class="contenido" tabindex="-1">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.menu :focus-visible,
.barra-movil :focus-visible {
  outline-color: var(--menta);
}

.contenido:focus {
  outline: none;
}

.app {
  display: grid;
  grid-template-columns: var(--menu-ancho) minmax(0, 1fr);
  min-height: 100vh;
  /* La columna del menú es oscura de arriba abajo aunque la página sea más alta que la ventana */
  background: linear-gradient(to right, var(--marca-oscuro) var(--menu-ancho), transparent var(--menu-ancho));
}

svg {
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.menu {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  height: 100vh;
  padding: 20px 18px;
  overflow-y: auto;
  background: var(--marca-oscuro);
  color: var(--texto-sobre-oscuro);
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--texto-sobre-oscuro);
  text-decoration: none;
}

.logo-cuadro {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: var(--menta);
  color: var(--marca-oscuro);
}

.logo-cuadro svg {
  stroke-width: 3;
}

.logo-texto {
  font: 700 20px var(--fuente-titulo);
}

.selector {
  display: flex;
  flex-direction: column;
  margin-top: 18px;
  padding: 10px 14px;
  border: 1px solid var(--borde-oscuro);
  border-radius: var(--radio-campo);
  background: var(--marca-medio);
  font-size: 13px;
}

.logo-empresa {
  max-width: 100%;
  max-height: 2.5rem;
  margin-bottom: 6px;
  padding: 4px 6px;
  border-radius: 6px;
  background: #fff;
  object-fit: contain;
  align-self: flex-start;
}

.selector strong {
  font-weight: 500;
}

.selector span {
  color: var(--texto-apagado-oscuro);
}

.grupos {
  flex: 1;
  margin-top: 10px;
}

.grupo h2 {
  margin: 18px 10px 6px;
  color: var(--titulo-grupo-oscuro);
  font: 600 11px var(--fuente);
  letter-spacing: 0.8px;
}

.item {
  display: block;
  padding: 7px 10px;
  border-radius: 8px;
  color: var(--texto-sobre-oscuro);
  font-size: 15px;
  text-decoration: none;
}

.item:hover {
  background: var(--marca-medio);
}

.item.activo {
  background: var(--menta);
  color: var(--marca-oscuro);
  font-weight: 600;
}

.pie {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 20px;
}

.cuenta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 0 4px;
  font-size: 13px;
}

.nombre {
  overflow: hidden;
  text-decoration: none;
  color: var(--texto-apagado-oscuro);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.salir {
  padding: 4px 10px;
  border: 1px solid var(--borde-oscuro);
  border-radius: 8px;
  background: var(--marca-medio);
  color: var(--texto-sobre-oscuro);
  font: 500 12px var(--fuente);
  cursor: pointer;
}

.soporte {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--radio-campo);
  background: var(--menta);
  color: var(--marca-oscuro);
  font-weight: 600;
  text-decoration: none;
}

.contenido {
  min-width: 0;
  padding: 24px 28px 40px;
}

.barra-movil,
.velo {
  display: none;
}

/* Tablet vertical y celular: menú colapsado (7.8) */
@media (max-width: 900px) {
  .app {
    grid-template-columns: minmax(0, 1fr);
    background: none;
  }

  .barra-movil {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 16px;
    background: var(--marca-oscuro);
    color: var(--texto-sobre-oscuro);
  }

  .hamburguesa {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border: 0;
    border-radius: 8px;
    background: var(--marca-medio);
    color: inherit;
    cursor: pointer;
  }

  .menu {
    position: fixed;
    z-index: 40;
    inset: 0 auto 0 0;
    width: var(--menu-ancho);
    transform: translateX(-100%);
    transition: transform 0.2s ease;
  }

  .menu-abierto .menu {
    transform: none;
  }

  .velo {
    position: fixed;
    z-index: 30;
    inset: 0;
    display: block;
    background: rgba(15, 42, 36, 0.35);
  }

  .contenido {
    padding: 16px;
  }
}
</style>
