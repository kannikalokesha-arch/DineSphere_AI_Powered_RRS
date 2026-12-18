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
    const savedDraft = JSON.parse(window.sessionStorage.getItem('dinesphere_booking_draft') || '{}');
    ['reservation_date', 'time', 'party_size', 'phone', 'special_request'].forEach((key) => {
      const el = bookingForm.querySelector(`#${key}`);
      if (savedDraft[key] && el && !el.value) el.value = String(savedDraft[key]);
    });
    bookingForm.addEventListener('submit', () => {
      window.sessionStorage.removeItem('dinesphere_booking_draft');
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
  const stopSpeakingButton = document.querySelector('#stop-speaking');
  const voiceNote = document.querySelector('#voice-note');
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
  let voiceSessionActive = false;
  let voiceState = 'IDLE'; // IDLE | GREETING | LISTENING | PROCESSING | SPEAKING | ERROR
  let speechDebounceTimer = null;
  let pendingTranscript = '';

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
      status.textContent = data.mode === 'demo'
        ? 'Concierge · demo mode'
        : (data.mode === 'unavailable' ? 'Concierge · unavailable' : `Concierge · ${data.mode}`);

      // Smart reservation autofill (persists draft across pages, only fills empty fields, never auto-submits)
      if (data.booking_draft && Object.keys(data.booking_draft).length > 0) {
        const prev = JSON.parse(window.sessionStorage.getItem('dinesphere_booking_draft') || '{}');
        const merged = { ...prev, ...data.booking_draft };
        window.sessionStorage.setItem('dinesphere_booking_draft', JSON.stringify(merged));
        if (bookingForm) {
          const filled = [];
          const map = {
            reservation_date: '#reservation_date',
            time: '#time',
            party_size: '#party_size',
            phone: '#phone',
            special_request: '#special_request',
          };
          Object.entries(map).forEach(([key, selector]) => {
            const val = merged[key];
            const el = bookingForm.querySelector(selector);
            if (val && el && !el.value) {
              el.value = String(val);
              filled.push(key.replace('_', ' '));
            }
          });
          if (filled.length > 0) {
            addMessage(`Populated form fields: ${filled.join(', ')}. Please review and click Confirm when ready.`, 'assistant');
          }
        } else {
          addMessage('I saved your booking details. Open "Find a table" (/reserve) to review and confirm.', 'assistant');
        }
      }

      // Two-way voice: speak aloud automatically when in an active voice session
      if (voiceSessionActive && 'speechSynthesis' in window && data.reply) {
        voiceState = 'SPEAKING';
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(data.reply);
        utterance.lang = 'en-IN';
        utterance.rate = 0.96;
        utterance.onstart = () => {
          status.textContent = 'Concierge · speaking';
          if (stopSpeakingButton) { stopSpeakingButton.hidden = false; stopSpeakingButton.disabled = false; }
        };
        const doneSpeaking = () => {
          if (stopSpeakingButton) { stopSpeakingButton.hidden = true; stopSpeakingButton.disabled = true; }
          if (voiceSessionActive) {
            window.setTimeout(() => startListening(), 150);
          } else {
            voiceState = 'IDLE';
            status.textContent = `Concierge · ${data.mode}`;
          }
        };
        utterance.onend = doneSpeaking;
        utterance.onerror = doneSpeaking;
        window.speechSynthesis.speak(utterance);
      } else if (voiceSessionActive) {
        window.setTimeout(() => startListening(), 150);
      }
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
    if (stopSpeakingButton) stopSpeakingButton.hidden = true;
    if (voiceNote) voiceNote.textContent = 'Voice input/output depends on your browser; typed chat is always available.';
  } else {
    stopSpeakingButton?.addEventListener('click', () => {
      window.speechSynthesis.cancel();
      stopSpeakingButton.hidden = true;
      stopSpeakingButton.disabled = true;
      status.textContent = 'Concierge · ready';
    });
    if (voiceNote) voiceNote.textContent = 'Voice input/output uses browser speech services where available. Check your browser’s privacy settings.';
  }

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let startListening = () => {};
  let stopVoiceSession = () => {};

  if (!SpeechRecognition) {
    if (voiceButton) voiceButton.disabled = true;
    if (voiceNote) voiceNote.textContent = 'Voice input is not available in this browser; you can still type to the concierge.';
  } else {
    const recognition = new SpeechRecognition();
    recognition.lang = 'en-IN';
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;

    stopVoiceSession = () => {
      voiceSessionActive = false;
      voiceState = 'IDLE';
      if (speechDebounceTimer) { window.clearTimeout(speechDebounceTimer); speechDebounceTimer = null; }
      pendingTranscript = '';
      try { recognition.stop(); } catch (_e) {}
      window.speechSynthesis?.cancel();
      voiceButton?.classList.remove('listening');
      voiceButton?.setAttribute('aria-label', 'Start voice conversation');
      if (stopSpeakingButton) { stopSpeakingButton.hidden = true; stopSpeakingButton.disabled = true; }
      status.textContent = 'Concierge · ready';
      if (voiceNote) voiceNote.textContent = 'Voice mode stopped. Click the microphone to start again.';
    };

    startListening = () => {
      if (!voiceSessionActive || voiceState === 'SPEAKING' || voiceState === 'PROCESSING') return;
      voiceState = 'LISTENING';
      pendingTranscript = '';
      try {
        recognition.start();
        voiceButton?.classList.add('listening');
        voiceButton?.setAttribute('aria-label', 'End voice conversation');
        status.textContent = 'Concierge · listening';
        if (voiceNote) voiceNote.textContent = 'Listening. Speak naturally—your message sends automatically when you pause.';
      } catch (_error) {
        // Ignore if recognition is already started
      }
    };

    voiceButton?.addEventListener('click', () => {
      if (voiceSessionActive) {
        stopVoiceSession();
        return;
      }
      voiceSessionActive = true;
      const greetingText = messages?.querySelector('.chat-bubble.assistant')?.textContent?.trim()
        || 'Good evening. I can guide you through booking a table or answer general questions.';
      if ('speechSynthesis' in window) {
        voiceState = 'GREETING';
        window.speechSynthesis.cancel();
        const greeting = new SpeechSynthesisUtterance(greetingText);
        greeting.lang = 'en-IN';
        greeting.rate = 0.96;
        greeting.onstart = () => {
          status.textContent = 'Concierge · speaking';
          if (stopSpeakingButton) { stopSpeakingButton.hidden = false; stopSpeakingButton.disabled = false; }
        };
        const afterGreeting = () => {
          if (stopSpeakingButton) { stopSpeakingButton.hidden = true; stopSpeakingButton.disabled = true; }
          if (voiceSessionActive) startListening();
        };
        greeting.onend = afterGreeting;
        greeting.onerror = afterGreeting;
        window.speechSynthesis.speak(greeting);
      } else {
        startListening();
      }
    });

    recognition.addEventListener('result', (event) => {
      if (!voiceSessionActive || voiceState !== 'LISTENING') return;
      let interim = '';
      let finalChunk = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const text = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalChunk += text;
        else interim += text;
      }
      if (finalChunk) pendingTranscript = `${pendingTranscript} ${finalChunk}`.trim();
      const display = `${pendingTranscript} ${interim}`.trim();
      if (input && display) input.value = display.slice(0, 800);

      if (finalChunk && pendingTranscript) {
        if (speechDebounceTimer) window.clearTimeout(speechDebounceTimer);
        speechDebounceTimer = window.setTimeout(() => {
          if (!voiceSessionActive || voiceState !== 'LISTENING' || !pendingTranscript) return;
          voiceState = 'PROCESSING';
          try { recognition.stop(); } catch (_e) {}
          if (input) input.value = pendingTranscript.slice(0, 800);
          pendingTranscript = '';
          chatForm?.requestSubmit();
        }, 700);
      }
    });

    recognition.addEventListener('end', () => {
      voiceButton?.classList.remove('listening');
      if (voiceSessionActive && voiceState === 'LISTENING') {
        window.setTimeout(() => startListening(), 200);
      }
    });

    recognition.addEventListener('error', (event) => {
      if (event.error === 'not-allowed') {
        voiceState = 'ERROR';
        voiceSessionActive = false;
        if (voiceNote) voiceNote.textContent = 'Microphone access was not granted. Enable microphone permission in your browser settings.';
      } else if (event.error !== 'no-speech' && event.error !== 'aborted') {
        if (voiceNote) voiceNote.textContent = 'Voice recognition paused. You can speak again or type your message.';
      }
    });
  }
})();
