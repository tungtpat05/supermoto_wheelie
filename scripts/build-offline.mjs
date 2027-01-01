import { build } from 'vite';
import { readFile, readdir, writeFile, mkdir } from 'node:fs/promises';

const dir = 'artifacts/offline-standalone';
await build({ mode:'offline', build:{ outDir:dir, copyPublicDir:false, emptyOutDir:true } });
const files = await readdir(dir+'/assets');
const asset = (prefix, suffix) => files.find(f => f.startsWith(prefix) && f.endsWith(suffix));
const js = await readFile(dir+'/assets/'+asset('index-','.js'),'utf8');
const css = await readFile(dir+'/assets/'+asset('index-','.css'),'utf8');
const template = await readFile(dir+'/index.html','utf8');
const environment = ['environment/textures/grass_color.jpg','environment/hdri/lebombo_1k.hdr'];
const embedded = [
  ...files.filter(name => name.endsWith('.glb')).map(name => 'assets/'+name),
  ...environment
];

const assets = new Map();
for (const file of embedded) {
  const b64 = await readFile((file.startsWith('assets/') ? dir : 'public')+'/'+file,'base64');
  if (!js.includes('/'+file)) throw new Error('Missing bundle reference '+file);
  const mime = file.endsWith('.jpg') ? 'image/jpeg' : 'application/octet-stream';
  assets.set('/'+file, 'data:'+mime+';base64,'+b64);
}
const code = js.replace(/\/(?:assets|environment)\/[\w./-]+/g, url => assets.get(url) ?? url);
for (const key of assets.keys()) {
  if (code.includes(key)) throw new Error('Unresolved offline asset '+key);
}
const html = template.replace(/<script type="module".*?<\/script>/, '')
  .replace(/<link rel="stylesheet".*?>/, () => '<style>'+css+'</style>')
  .replace('</body>', () => '<script type="module">'+code.replace(/<\/script/gi,'<\\/script')+'</script></body>');
await mkdir('artifacts',{recursive:true});
await writeFile('artifacts/SupermotoWheelie.html',html);
console.log('Offline build: artifacts/SupermotoWheelie.html');
