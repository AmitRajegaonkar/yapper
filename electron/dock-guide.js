window.yapper.onDockPreview(dock => {
  if (dock === 'show') {
    requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add('visible')));
    return;
  }
  if (dock === 'hide') {
    document.body.classList.remove('visible');
    return;
  }
  document.body.classList.remove('preview-left','preview-right','preview-bottom');
  if (['left','right','bottom'].includes(dock)) document.body.classList.add('preview-'+dock);
});
