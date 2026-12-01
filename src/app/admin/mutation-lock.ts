/** Guard the interval before React commits a disabled button to the DOM. */
export function createMutationLock() {
 let locked = false;
 return {
  acquire(): (() => void) | null {
   if (locked) return null;
   locked = true;
   let released = false;
   return () => {
    if (released) return;
    released = true;
    locked = false;
   };
  },
 };
}
