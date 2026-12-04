// A gentle hint that appears when the player has done nothing for a while on a screen that
// is waiting for them. Closing it hides that hint for the rest of the browser session.
export function useIdleHint(key: string, active: Ref<boolean>, delayMs = 12_000) {
  const visible = ref(false)
  const storageKey = `hint-dismissed:${key}`
  let timer: ReturnType<typeof setTimeout> | undefined

  const dismissed = () => sessionStorage.getItem(storageKey) === '1'

  function arm() {
    clearTimeout(timer)
    visible.value = false
    if (active.value && !dismissed()) timer = setTimeout(() => { visible.value = true }, delayMs)
  }

  function dismiss() {
    sessionStorage.setItem(storageKey, '1')
    clearTimeout(timer)
    visible.value = false
  }

  const onActivity = () => { if (!visible.value) arm() }

  onMounted(() => {
    window.addEventListener('pointerdown', onActivity)
    window.addEventListener('keydown', onActivity)
    arm()
  })
  onBeforeUnmount(() => {
    clearTimeout(timer)
    window.removeEventListener('pointerdown', onActivity)
    window.removeEventListener('keydown', onActivity)
  })
  watch(active, arm)

  return { visible, dismiss, show: () => { if (!dismissed()) visible.value = true } }
}
