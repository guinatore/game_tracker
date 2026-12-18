import { ref } from 'vue'
import { toError } from '@/utils/error'

/*
A write to the API, from a control that shows its own error. send() awaits the request:
on success it clears the error and calls onDone, on failure it keeps the message.
*/
export function useWrite(onDone: () => void) {
  const error = ref<string>()

  async function send(request: Promise<unknown>): Promise<void> {
    try {
      await request
      error.value = undefined
      onDone()
    } catch (cause) {
      error.value = toError(cause).message
    }
  }

  return { error, send }
}
