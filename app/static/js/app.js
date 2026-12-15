(() => {
  const menuButton = document.querySelector('.mobile-menu-toggle');
  const mobileMenu = document.querySelector('.mobile-menu');
  if (menuButton && mobileMenu) {
    menuButton.addEventListener('click', () => {
      const expanded = menuButton.getAttribute('aria-expanded') === 'true';
      menuButton.setAttribute('aria-expanded', String(!expanded));
      mobileMenu.hidden = expanded;
    });
  }

  document.querySelectorAll('.flash-close').forEach((button) => {
    button.addEventListener('click', () => button.closest('.flash')?.remove());
  });

  document.querySelectorAll('form[data-confirm], form').forEach((form) => {
    const submitter = form.querySelector('[data-confirm]');
    if (!submitter) return;
    form.addEventListener('submit', (event) => {
      const message = submitter.getAttribute('data-confirm') || 'Подтвердить действие?';
      if (!window.confirm(message)) event.preventDefault();
    });
  });
})();
