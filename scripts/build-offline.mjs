import { build } from 'vite';
import { readFile, readdir, writeFile, mkdir } from 'node:fs/promises';

const dir = 'dist/yz-standalone';
await build({ mode:'yz-offline', build:{ outDir:dir, copyPublicDir:false, emptyOutDir:true } });
const files = await readdir(dir+'/assets');
const asset = (prefix, suffix) => files.find(f => f.startsWith(prefix) && f.endsWith(suffix));
const js = await readFile(dir+'/assets/'+asset('index-','.js'),'utf8');
const css = await readFile(dir+'/assets/'+asset('index-','.css'),'utf8');
const template = await readFile(dir+'/index.html','utf8');
const environment = ['environment/textures/grass_color.jpg','environment/hdri/lebombo_1k.hdr'];
const embedded = [
  ...['yamaha_yz_125-', 'adv-'].map(name => 'assets/'+asset(name,'.glb')),
  ...environment
];

let code = js;
for (const file of embedded) {
  const b64 = await readFile((file.startsWith('assets/') ? dir : 'public')+'/'+file,'base64');
  if (!code.includes('/'+file)) throw new Error('Missing bundle reference '+file);
  const mime = file.endsWith('.jpg') ? 'image/jpeg' : 'application/octet-stream';
  code = code.replaceAll('/'+file, () => 'data:'+mime+';base64,'+b64);
}
const html = template.replace(/<script type="module".*?<\/script>/, '')
  .replace(/<link rel="stylesheet".*?>/, () => '<style>'+css+'</style>')
  .replace('</body>', () => '<script type="module">'+code.replace(/<\/script/gi,'<\\/script')+'</script></body>');
await mkdir('artifacts',{recursive:true});
await writeFile('artifacts/YZ125.html',html);
console.log('Offline build: artifacts/YZ125.html');
