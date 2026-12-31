// Exercise the packaged JXA program without opening an actual macOS dialog.
const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../scripts/macos_picker.js"), "utf8");
const frame = (x,y,width,height) => ({origin:{x,y},size:{width,height}});
const displays = [
  {frame:frame(0,0,1440,900),visibleFrame:frame(0,60,1440,816)},
  {frame:frame(-1920,0,1920,1080),visibleFrame:frame(-1920,0,1920,1056)},
  {frame:frame(0,-900,1440,900),visibleFrame:frame(0,-900,1440,876)}
];
function test(point, result, expected) {
  let activated = false, origin;
  const folder = "/Users/Name/Desktop/簡報 O'Neil";
  const panel = {
    frame:frame(0,0,640,480), setFrameOrigin:p=>{origin=p;},
    get runModal(){assert.ok(activated);return result;},
    get URL(){assert.equal(result,1);return {path:folder};}
  };
  const $ = {
    NSApplication:{sharedApplication:{
      setActivationPolicy(){}, activateIgnoringOtherApps(flag){activated=flag;}
    }},
    NSOpenPanel:{openPanel:panel}, NSURL:{fileURLWithPath:p=>p},
    NSEvent:{mouseLocation:point}, NSScreen:{screens:{count:displays.length,objectAtIndex:i=>displays[i]}},
    NSMakePoint:(x,y)=>[x,y]
  };
  const ctx = {$, ObjC:{import(){},unwrap:value=>value}};
  vm.runInNewContext(source, ctx);
  assert.equal(ctx.run([folder]),result===1?folder:"");
  assert.equal(panel.directoryURL,folder);
  assert.equal(panel.canChooseFiles,false);
  assert.equal(panel.canChooseDirectories,true);
  assert.equal(panel.allowsMultipleSelection,false);
  assert.deepEqual(origin,expected);
}
test({x:-1,y:50},1,[-1280,288]);
test({x:0,y:50},0,[400,228]);
test({x:90,y:-1},1,[400,-702]);
test({x:4096,y:10},0,undefined);
test(null,1,undefined);
console.log("macOS picker simulation OK");
