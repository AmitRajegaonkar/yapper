window.yapper.onDockPreview(dock => {
  if (dock === 'show') {
    return;
  }
  if (dock === 'hide') {
    return;
  }
  document.body.classList.remove('preview-left','preview-right','preview-bottom');
  if (['left','right','bottom'].includes(dock)) document.body.classList.add('preview-'+dock);
});
