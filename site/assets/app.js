// Minimal site behaviour: mobile menu + sidebar filter.
(function () {
  var toggle = document.getElementById('menu-toggle');
  var sidebar = document.getElementById('sidebar');
  if (toggle && sidebar) {
    toggle.addEventListener('click', function () {
      var open = sidebar.classList.toggle('open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  var filter = document.getElementById('filter');
  if (filter && sidebar) {
    filter.addEventListener('input', function () {
      var q = filter.value.trim().toLowerCase();
      sidebar.querySelectorAll('.side-group').forEach(function (group) {
        var shown = 0;
        group.querySelectorAll('li').forEach(function (li) {
          var hit = !q || li.textContent.toLowerCase().indexOf(q) !== -1;
          li.classList.toggle('hidden', !hit);
          if (hit) shown++;
        });
        group.style.display = shown ? '' : 'none';
      });
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === '/' && document.activeElement !== filter) {
        e.preventDefault(); filter.focus();
      }
    });
  }
})();
