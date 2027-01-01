/**
 * The Kharka Resort — Web Push Notifications (VAPID) & 1st-Time Prompt Handler
 */

function urlB64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding)
    .replace(/\-/g, '+')
    .replace(/_/g, '/');

  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);

  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

async function subscribeToPushNotifications(isInteractive = true) {
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
    if (isInteractive) alert('Web Push Notifications are not supported in your browser.');
    return;
  }

  try {
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      if (isInteractive) {
        localStorage.setItem('kharka_notify_decision', 'blocked');
      }
      return;
    }

    localStorage.setItem('kharka_notify_decision', 'granted');

    const registration = await navigator.serviceWorker.ready;
    const vapidKey = window.VAPID_PUBLIC_KEY;

    if (!vapidKey) {
      console.warn('VAPID public key not set.');
      return;
    }

    const convertedVapidKey = urlB64ToUint8Array(vapidKey);

    const subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: convertedVapidKey
    });

    // Send subscription payload to Django backend
    const response = await fetch('/notifications/subscribe/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(subscription)
    });

    const result = await response.json();
    if (result.status === 'success') {
      if (isInteractive) {
        const toast = document.getElementById('notifyPromptToast');
        if (toast) toast.classList.remove('show');
        const pushBtnMobile = document.getElementById('pushNotifyBtnMobile');
        if (pushBtnMobile) {
          pushBtnMobile.innerHTML = '<span class="material-symbols-outlined" style="font-size:1.15rem; color:#4CAF50;">check_circle</span><span>Notifications Enabled</span>';
        }
      }
    } else {
      console.error('Subscription error:', result);
    }
  } catch (err) {
    if (isInteractive) {
      console.warn('Web Push subscription unavailable:', err);
    } else {
      console.debug('Silent Web Push sync skipped:', err);
    }
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const pushBtn = document.getElementById('pushNotifyBtn');
  const pushBtnMobile = document.getElementById('pushNotifyBtnMobile');
  const promptToast = document.getElementById('notifyPromptToast');
  const allowBtn = document.getElementById('notifyPromptAllow');
  const blockBtn = document.getElementById('notifyPromptBlock');

  // Manual Header Buttons
  if (pushBtn) pushBtn.addEventListener('click', () => subscribeToPushNotifications(true));
  if (pushBtnMobile) pushBtnMobile.addEventListener('click', () => subscribeToPushNotifications(true));

  // Silently sync existing granted permission on page load so device stays registered
  if ('Notification' in window && Notification.permission === 'granted') {
    subscribeToPushNotifications(false);
    if (pushBtnMobile) {
      pushBtnMobile.innerHTML = '<span class="material-symbols-outlined" style="font-size:1.15rem; color:#4CAF50;">check_circle</span><span>Notifications Enabled</span>';
    }
  }

  // 1st Time Visit Automatic Prompt Logic
  if (promptToast && 'Notification' in window) {
    const decision = localStorage.getItem('kharka_notify_decision');
    const currentPermission = Notification.permission;

    // Only show if user has not already made a choice and permission is still default ('default')
    if (!decision && currentPermission === 'default') {
      // Delay 1.8 seconds after first page load for a smooth, non-intrusive entrance
      setTimeout(() => {
        promptToast.classList.add('show');
      }, 1800);

      // User clicks "Allow"
      if (allowBtn) {
        allowBtn.addEventListener('click', async () => {
          promptToast.classList.remove('show');
          await subscribeToPushNotifications(true);
        });
      }

      // User clicks "Later / Block"
      if (blockBtn) {
        blockBtn.addEventListener('click', () => {
          promptToast.classList.remove('show');
          localStorage.setItem('kharka_notify_decision', 'dismissed');
        });
      }
    }
  }
});
