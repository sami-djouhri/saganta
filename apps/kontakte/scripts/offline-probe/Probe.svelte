<script lang="ts">
  // Echtes Layout um die gewaehlte Seite, wie SvelteKit es zusammensetzt.
  import Layout from '../../src/routes/+layout.svelte';
  let { Seite, daten, layout, form = null }: { Seite: any; daten: Record<string, unknown>; layout: Record<string, unknown>; form?: unknown } = $props();
</script>

<Layout data={layout as any}>
  <Seite data={daten} {form} />
</Layout>
