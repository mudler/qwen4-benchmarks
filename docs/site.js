'use strict';
(function () {
  var root = document.documentElement;
  var theme = document.getElementById('theme');
  function dark() {
    var set = root.dataset.theme;
    return set ? set === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  }
  if (theme) {
    theme.hidden = false;
    theme.textContent = dark() ? 'Light' : 'Dark';
    theme.addEventListener('click', function () {
      var next = dark() ? 'light' : 'dark';
      root.dataset.theme = next;
      try { localStorage.setItem('theme', next); } catch (e) {}
      theme.textContent = next === 'dark' ? 'Light' : 'Dark';
    });
  }
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.selector .devices button'));
  var panels = Array.prototype.slice.call(document.querySelectorAll('.panel'));
  if (!panels.length) return;
  function pick(gpu, push) {
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b.value === gpu)); });
    panels.forEach(function (p) { p.hidden = p.dataset.gpu !== gpu; });
    if (push) {
      var url = new URL(location.href);
      url.searchParams.set('gpu', gpu);
      history.replaceState(null, '', url);
    }
  }
  var wanted = new URLSearchParams(location.search).get('gpu');
  var start = buttons.some(function (b) { return b.value === wanted; }) ? wanted
    : (buttons.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; })[0] || buttons[0]).value;
  document.querySelector('.selector').hidden = false;
  pick(start, false);
  buttons.forEach(function (b) { b.addEventListener('click', function () { pick(b.value, true); }); });
}());
(function () {
  Array.prototype.forEach.call(document.querySelectorAll('.viewsel'), function (box) {
    var panel = box.closest('.panel');
    var buttons = Array.prototype.slice.call(box.querySelectorAll('button'));
    buttons.forEach(function (b) {
      b.addEventListener('click', function () {
        buttons.forEach(function (o) { o.setAttribute('aria-pressed', String(o === b)); });
        Array.prototype.forEach.call(panel.querySelectorAll('.view'), function (v) { v.hidden = v.dataset.view !== b.value; });
      });
    });
  });
}());
