/**
 * NEXUS · AI & Blockchain Smart Recruitment & Career Guidance
 * Nav active state, form helpers
 */
(function () {
  'use strict';

  function setActiveNav() {
    var path = window.location.pathname.replace(/\/$/, '') || '/';
    document.querySelectorAll('.nav-links a[href]').forEach(function (a) {
      var href = (a.getAttribute('href') || '').replace(/\/$/, '') || '/';
      if (href === '#' || !href) return;
      if (path === href || (path === '' && href === '/')) {
        a.classList.add('active');
      } else {
        a.classList.remove('active');
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', setActiveNav);
  } else {
    setActiveNav();
  }
})();
