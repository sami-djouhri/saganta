<script lang="ts">
  import '../app.css';
  import {
    TopBar,
    UpdateBanner,
    CommandPalette,
    buildAppCommands,
    PageContainer,
  } from '@saganta/ui';
  import type { LayoutData } from './$types';

  interface Props {
    children: import('svelte').Snippet;
    data: LayoutData;
  }
  let { children, data }: Props = $props();
</script>

<UpdateBanner />

<div class="min-h-dvh bg-surface text-text">
  <TopBar app="Post" user={data.user} currentAppId="post" host={data.host}>
    {#snippet actions()}
      {#if data.user}<CommandPalette commands={buildAppCommands('post', data.host)} />{/if}
    {/snippet}
  </TopBar>
  <PageContainer breite="lesen">
    {@render children()}
  </PageContainer>
</div>
