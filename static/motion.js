(() => {
  const selectors = '.section-heading, .news-main, .side-ad, .banner-ad, .subject-card, .test-card, .latest-grid article, .page-card, .chapter-block, .content-panel';
  const reveal = (root = document) => {
    root.querySelectorAll?.(selectors).forEach((el) => {
      if (el.dataset.motionObserved) return;
      el.dataset.motionObserved = '1';
      observer.observe(el);
    });
  };
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add('motion-visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.12, rootMargin: '0px 0px -35px 0px' });

  document.documentElement.classList.add('motion-enabled');
  reveal();
  const watcher = new MutationObserver((records) => {
    records.forEach((record) => record.addedNodes.forEach((node) => {
      if (node.nodeType === 1) {
        if (node.matches?.(selectors)) reveal(node.parentNode || document);
        else reveal(node);
      }
    }));
  });
  watcher.observe(document.body, { childList: true, subtree: true });
})();
