try {
  const theme = localStorage.getItem('lanka-theme');
  if (['auto', 'light', 'dark'].includes(theme)) document.documentElement.dataset.theme = theme;
} catch (_) {}
