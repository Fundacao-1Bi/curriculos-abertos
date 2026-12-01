/** Only the most recent requested inspection may update the visible result. */
export function createLatestRead() {
 let generation=0;
 return {
  invalidate(){generation++;},
  async run<T>(read:()=>Promise<T>,success:(value:T)=>void,failure:(error:unknown)=>void) {
   const request=++generation;
   try {const value=await read();if(request===generation)success(value);}
   catch(error){if(request===generation)failure(error);}
  },
 };
}
