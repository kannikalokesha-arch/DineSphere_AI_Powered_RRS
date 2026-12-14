(() => {
  'use strict';
  const root = document.documentElement;
  root.classList.add('js-motion');

  const revealItems = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const observer = new IntersectionObserver((entries, current) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          current.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    revealItems.forEach((element) => observer.observe(element));
  } else {
    revealItems.forEach((element) => element.classList.add('is-visible'));
  }

  const menuButton = document.querySelector('.menu-toggle');
  const nav = document.querySelector('#main-nav');
  if (menuButton && nav) {
    menuButton.addEventListener('click', () => {
      const opening = menuButton.getAttribute('aria-expanded') !== 'true';
      menuButton.setAttribute('aria-expanded', String(opening));
      nav.classList.toggle('nav-open', opening);
    });
    nav.addEventListener('click', (event) => {
      if (event.target.closest('a')) {
        nav.classList.remove('nav-open');
        menuButton.setAttribute('aria-expanded', 'false');
      }
    });
  }

  document.querySelectorAll('form[data-confirm]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      if (!window.confirm(form.dataset.confirm || 'Continue?')) event.preventDefault();
    });
  });
  const bookingForm = document.querySelector('#reservation-form');
  if (bookingForm) {
    bookingForm.addEventListener('submit', () => {
      const button = document.querySelector('#booking-submit');
      if (button && bookingForm.reportValidity()) {
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
        button.firstChild.textContent = 'Saving your table… ';
      }
    });
  }

  const panel = document.querySelector('#concierge-panel');
  const openButton = document.querySelector('#concierge-open');
  const closeButton = document.querySelector('#concierge-close');
  const chatForm = document.querySelector('#chat-form');
  const input = document.querySelector('#chat-input');
  const messages = document.querySelector('#chat-messages');
  const status = document.querySelector('#concierge-mode');
  const voiceButton = document.querySelector('#voice-button');
  const readButton = document.querySelector('#read-reply');
  const voiceNote = document.querySelector('#voice-note');
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
  let lastReply = '';

  const setPanel = (opened) => {
    if (!panel) return;
    panel.classList.toggle('is-open', opened);
    panel.setAttribute('aria-hidden', String(!opened));
    if (opened) window.setTimeout(() => input?.focus(), 40);
    openButton?.setAttribute('aria-expanded', String(opened));
  };
  openButton?.setAttribute('aria-expanded', 'false');
  openButton?.addEventListener('click', () => setPanel(!panel.classList.contains('is-open')));
  closeButton?.addEventListener('click', () => {
    window.speechSynthesis?.cancel();
    setPanel(false);
    openButton?.focus();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && panel?.classList.contains('is-open')) setPanel(false);
  });

  const addMessage = (text, who, extraClass = '') => {
    const bubble = document.createElement('p');
    bubble.className = `chat-bubble ${who}${extraClass ? ` ${extraClass}` : ''}`;
    bubble.textContent = text;
    messages?.appendChild(bubble);
    if (messages) messages.scrollTop = messages.scrollHeight;
    return bubble;
  };
  chatForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const message = input?.value.trim() || '';
    if (!message || message.length > 800) return;
    addMessage(message, 'guest');
    input.value = '';
    input.disabled = true;
    const pending = addMessage('Thinking through that…', 'assistant', 'pending');
    status.textContent = 'Concierge · thinking';
    try {
      const response = await fetch('/api/concierge', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
        body: JSON.stringify({ message }),
        credentials: 'same-origin',
        signal: AbortSignal.timeout(21000),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'The concierge is unavailable right now.');
      pending.textContent = data.reply;
      lastReply = data.reply;
      if (readButton && 'speechSynthesis' in window) readButton.disabled = false;
      status.textContent = data.mode === 'demo' ? 'Concierge · demo mode' : `Concierge · ${data.mode}`;
    } catch (_error) {
      pending.textContent = 'I could not reach the concierge just now. Please try again or visit the reservation page.';
      status.textContent = 'Concierge · ready';
    } finally {
      pending.classList.remove('pending');
      input.disabled = false;
      input.focus();
    }
  });

  if (!('speechSynthesis' in window)) {
    if (readButton) readButton.disabled = true;
    if (voiceNote) voiceNote.textContent = 'Voice input/output depends on your browser; typed chat is always available.';
  } else {
    readButton?.addEventListener('click', () => {
      if (!lastReply) return;
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(lastReply);
      utterance.lang = 'en-IN';
      utterance.rate = 0.94;
      window.speechSynthesis.speak(utterance);
    });
    if (voiceNote) voiceNote.textContent = 'Voice input/output uses browser speech services where available. Check your browser’s privacy settings.';
  }

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    if (voiceButton) voiceButton.disabled = true;
    if (voiceNote) voiceNote.textContent = 'Voice input is not available in this browser; you can still type to the concierge.';
  } else {
    const recognition = new SpeechRecognition();
    recognition.lang = 'en-IN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    voiceButton?.addEventListener('click', () => {
      if (voiceButton.classList.contains('listening')) {
        recognition.stop();
        return;
      }
      try {
        recognition.start();
        voiceButton.classList.add('listening');
        voiceButton.setAttribute('aria-label', 'Stop voice input');
        if (voiceNote) voiceNote.textContent = 'Listening. Your browser transcribes this audio; only the text is sent to DineSphere.';
      } catch (_error) {
        if (voiceNote) voiceNote.textContent = 'Microphone is unavailable. Check browser permissions or type your question.';
      }
    });
    recognition.addEventListener('result', (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript;
      if (transcript && input) input.value = transcript.slice(0, 800);
      input?.focus();
    });
    recognition.addEventListener('end', () => {
      voiceButton?.classList.remove('listening');
      voiceButton?.setAttribute('aria-label', 'Speak a question');
    });
    recognition.addEventListener('error', (event) => {
      if (voiceNote) voiceNote.textContent = event.error === 'not-allowed'
        ? 'Microphone access was not granted. You can type your question instead.'
        : 'Voice input stopped. Your typed message can still be sent.';
    });
  }
})();
