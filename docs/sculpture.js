'use strict';

// A closed glass light pipe, a wavy halo or a straight bar. Each cross-section
// is built in the plane perpendicular to the tangent, keeping the tube circular
// through the bends. Output colors remain on the same 60-pixel axis in all views.
function lightStage(container) {
  const tau = Math.PI * 2, samples = 60;
  const sin = Math.sin, cos = Math.cos;
  let canvas, renderer, form = 'Loop', theta = 0, phi = 0, progress = 0;
  let colors, brightness, density = Math.min(Math.max(devicePixelRatio || 1,1.35), 2);
  let width, height, viewScale, ticking = 0, old = 0, slow = 0;

  function point(u) {
    const t = (u - .5) * tau;
    if (form === 'Halo') return [1.34 * sin(t), .84 * cos(t) + .34 * sin(t * 3), .76 * cos(t) - .1 * sin(t)];
    if (form === 'Strip') return [(u - .5) * 3.62, 0, 0];
    return [1.63 * sin(t), .70 * sin(t * 2) + .28 * sin(t), .79 * cos(t) + .18 * sin(t * 2)];
  }
  function frame() {
    const yaw = theta + (form === 'Strip' ? 0 : .12 * sin(progress));
    const pitch = phi + (form === 'Strip' ? 0 : -.15 + .115 * cos(progress));
    const roll = form === 'Strip' ? 0 : .095 + .06 * sin(.72 * progress);
    const rotate = ([x,y,z]) => {
      const a = x * cos(yaw) + z * sin(yaw);
      const b = z * cos(yaw) - x * sin(yaw);
      const c = y * cos(pitch) - b * sin(pitch);
      return [a * cos(roll) - c * sin(roll), c * cos(roll) + a * sin(roll), b * cos(pitch) + y * sin(pitch)];
    };
    // Fit the projected silhouette during free rotation, including the shell.
    const radius = form === 'Strip' ? .112 : .224;
    let maxX = 2.14, maxY = form === 'Strip' ? .5 : 1.51;
    for (let i=0; i<=60; i++) {
      const [x,y,z] = rotate(point(i/60));
      const near = .89*(1 - (z + radius)*.106);
      maxX = Math.max(maxX, (Math.abs(x)+radius)/near);
      maxY = Math.max(maxY, (Math.abs(y)+radius)/near);
    }
    viewScale = Math.min(width/maxX, height/maxY)*.5;
    return rotate;
  }
  function geometry() {
    const normalize = vec => {
      const length = Math.hypot(...vec);
      return vec.map(x => x / length);
    };
    const cross = ([x,y,z],[a,b,c]) => [y*c-z*b,z*a-x*c,x*b-y*a];
    const slices = 480, sides = 32;
    const vertices = [], indices = [];
    for (let i = 0; i <= slices; i++) {
      const u = i / slices, center = point(u), prev = point(u - .0001);
      const axis = normalize(point(u + .0001).map((x,k) => x - prev[k]));
      const v1 = normalize(cross(axis, [0,0,1])), v2 = cross(axis,v1);
      const radius = form === 'Strip' ? .112 : .224;
      for (let j = 0; j <= sides; j++) {
        const v = j / sides;
        const n = v1.map((x,k) => cos(tau*v) * x + sin(tau*v) * v2[k]);
        vertices.push(...center.map((x,k) => x + radius*n[k]), ...n, u,v);
        if (i === slices || j === sides) continue;
        const a = i * (sides + 1) + j, b = a + sides + 1;
        indices.push(a,b,a+1,b,b+1,a+1);
      }
    }
    // The two open ends of a straight strip need caps when viewed end-on.
    if (form === 'Strip') {
      for (const u of [0,1]) {
        const root = vertices.length/8;
        vertices.push(...point(u),u ? 1 : -1,0,0,u,.5);
        const first=u*slices*(sides+1);
        for (let i=0;i<sides;i++) indices.push(root,first+i,first+i+1);
      }
    }
    return {vertices: new Float32Array(vertices), indices: new Uint16Array(indices)};
  }
  function webgl(gl) {
    // Draw the solid in depth order. A pair of separable low-resolution
    // bloom passes keeps bright filaments sharp and the spill soft.
    function program(vert, frag) {
      const p = gl.createProgram();
      for (const [type,source] of [[gl.VERTEX_SHADER,vert],[gl.FRAGMENT_SHADER,frag]]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, '#version 300 es\nprecision highp float;\n' + source);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
        gl.attachShader(p, shader);
        gl.deleteShader(shader);
      }
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
      gl.useProgram(p);
      const uniforms = {};
      for (let i = 0; i < gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS); i++) {
        const name = gl.getActiveUniform(p,i).name;
        uniforms[name] = gl.getUniformLocation(p,name);
      }
      return {p,...uniforms};
    }

    const tube = program(`
      layout(location=0) in vec3 position;
      layout(location=1) in vec3 normal;
      layout(location=2) in vec2 texcoord;
      uniform mat3 rotation;
      uniform vec2 size;
      out vec3 N;
      out vec2 uv;
      out vec3 eye;
      out float depth;
      void main() {
        vec3 point = rotation*position;
        float w = 1.0 - point.z*.106;
        gl_Position = vec4(size*point.xy, -point.z*.2, w);
        eye = vec3(0.,0.,9.434) - point;
        depth = point.z;
        uv = texcoord;
        N = rotation*normal;
      }`, `
      in vec3 N;
      in vec3 eye;
      in vec2 uv;
      in float depth;
      uniform sampler2D strip;
      uniform float power;
      out vec4 outColor;
      float gaussian(float v) { return exp(-v*v); }
      void main(){
        vec3 V = normalize(eye), n = normalize(N);
        float facing = clamp(dot(n,V),0.,1.);
        vec3 R = reflect(-V,n);
        float ax = 59.*uv.x;
        vec3 rgb = texture(strip,vec2((ax+.5)/60.,.5)).rgb;
        float luminance = max(max(rgb.r,rgb.g),rgb.b);
        vec3 hue = rgb / max(.018,luminance);
        float intensity = pow(luminance,.52)*power;
        float zone = abs(fract(ax+.5)-.5);
        float fresnel = pow(1.-facing,2.);
        float band = sin(6.283185*(uv.y*17.+uv.x*13.));
        float thin = pow(.5 + .5*band, 6.);
        float corona = gaussian((facing-.68)*7.);
        float beam = gaussian((facing-.91)*23.);
        float rim = gaussian((facing-.24)*16.);
        float lens = gaussian((facing-.64)*23.);
        float led = gaussian(zone*6.2) * smoothstep(.72,.99,facing);
        float gap = smoothstep(.452,.498,zone);
        float edge = gaussian((zone-.445)*64.);
        float tangentLight = pow(max(0., dot(R,normalize(vec3(-.3,1.,.55)))),10.);
        float lowLight = pow(max(0.,dot(R,normalize(vec3(.62,-.5,.5)))),11.);
        float longSpec = gaussian((R.y-.58)*21.) * smoothstep(-.5,.45,R.z);
        float sharpSpec = gaussian((R.y-.43)*42.) * smoothstep(-.5,.27,R.z);
        float spec = .015 + .36*tangentLight + .15*lowLight + .62*longSpec + .36*rim + .28*sharpSpec;
        float cable = .16*thin+.49*corona+.52*beam+.68*lens;
        float body = (1.-fresnel)*(.31 + .68*facing) + .25*rim;
        vec3 emitted = intensity*pow(hue,vec3(1.43))*(body + cable + .77*led);
        emitted += pow(intensity,1.8)*(.11+.09*thin+.44*led+.23*beam+.22*lens)*pow(hue,vec3(.39));
        vec3 glass = vec3(.86,.91,1.)*(spec+fresnel*.12)*(.41+.59*intensity);
        vec3 light = emitted+glass;
        light *= 1.-.15*gap;
        light += .09*edge*(hue*intensity+.12);
        light *= clamp(.93+.21*depth,.52,1.15);
        outColor = vec4(light,1.);
      }`);
    const fullscreen = `
      out vec2 uv;
      void main() {
        vec2 q=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
        uv=q;
        gl_Position=vec4(q*2.-1.,0.,1.);
      }`;
    const blur = program(fullscreen, `
      in vec2 uv;
      uniform sampler2D tex;
      uniform vec2 d;
      out vec4 col;
      void main() {
        vec3 sum=texture(tex,uv).rgb*.227027;
        sum+=(texture(tex,uv+d*1.384615).rgb+texture(tex,uv-d*1.384615).rgb)*.316216;
        sum+=(texture(tex,uv+d*3.230769).rgb+texture(tex,uv-d*3.230769).rgb)*.070270;
        col=vec4(sum,1.);
      }`);
    const composite = program(fullscreen, `
      in vec2 uv;
      uniform sampler2D clean;
      uniform sampler2D glow;
      uniform sampler2D ambient;
      out vec4 col;
      void main() {
        vec4 c=texture(clean,uv);
        vec3 nearLight=texture(glow,uv).rgb;
        vec3 farLight=texture(ambient,uv).rgb;
        vec3 room=vec3(.029,.029,.037);
        vec3 light=c.rgb + (1.-c.a*.78)*(.56*nearLight + .74*farLight);
        vec2 e=smoothstep(vec2(0.),vec2(.12),min(uv,1.-uv));
        float fade=e.x*e.y;
        float grain=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
        col=vec4(room + light*mix(fade,1.,c.a) + (grain-.5)/230.,1.);
      }`);
    const vertices = gl.createBuffer(), indices = gl.createBuffer();
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,vertices);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices);
    for (const [loc,count,offset] of [[0,3,0],[1,3,12],[2,2,24]]) {
      gl.vertexAttribPointer(loc,count,gl.FLOAT,false,32,offset);
      gl.enableVertexAttribArray(loc);
    }
    gl.bindVertexArray(null);
    function texture() {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D,tex);
      for (const pname of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D,pname,gl.LINEAR);
      for (const pname of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D,pname,gl.CLAMP_TO_EDGE);
      return tex;
    }
    const palette = texture(), bytes = new Uint8Array(60*4);
    function layer(z = false) {
      const tex = texture(), fbo = gl.createFramebuffer();
      const depth = z ? gl.createRenderbuffer() : null;
      gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tex,0);
      if (z) {
        gl.bindRenderbuffer(gl.RENDERBUFFER,depth);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth);
      }
      return {tex,fbo,depth};
    }
    const solid = layer(true), bloom = layer(), temp = layer(), spill = layer();
    function size(target,w,h) {
      target.w=w; target.h=h;
      gl.bindTexture(gl.TEXTURE_2D,target.tex);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      if (target.depth) {
        gl.bindRenderbuffer(gl.RENDERBUFFER,target.depth);
        gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,w,h);
      }
    }
    function setTarget(target) {
      gl.bindFramebuffer(gl.FRAMEBUFFER,target?.fbo || null);
      gl.viewport(0,0,target?.w || width,target?.h || height);
    }
    function assign(location,tex,i) {
      gl.activeTexture(gl.TEXTURE0+i);
      gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.uniform1i(location,i);
    }
    function diffuse(input,out,x,y) {
      setTarget(out);
      assign(blur.tex,input.tex,0);
      gl.uniform2f(blur.d,x/out.w,y/out.h);
      gl.drawArrays(gl.TRIANGLES,0,3);
    }
    let count;
    return {
      shape() {
        const mesh = geometry();
        gl.bindVertexArray(vao);
        gl.bindBuffer(gl.ARRAY_BUFFER,vertices);
        gl.bufferData(gl.ARRAY_BUFFER,mesh.vertices,gl.STATIC_DRAW);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,mesh.indices,gl.STATIC_DRAW);
        gl.bindVertexArray(null);
        count = mesh.indices.length;
      },
      resize() {
        size(solid,width,height);
        for (const target of [bloom,temp,spill]) size(target,Math.ceil(width/4),Math.ceil(height/4));
      },
      render(rotate) {
        gl.useProgram(tube.p);
        gl.bindVertexArray(vao);
        setTarget(solid);
        gl.enable(gl.DEPTH_TEST);
        gl.clearColor(0,0,0,0);
        gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
        assign(tube.strip,palette,0);
        colors.forEach((rgb,i) => bytes.set([Math.round(rgb[0]), Math.round(rgb[1]), Math.round(rgb[2]), 255],i*4));
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,samples,1,0,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
        gl.uniformMatrix3fv(tube.rotation,false,[...rotate([1,0,0]),...rotate([0,1,0]),...rotate([0,0,1])]);
        gl.uniform2f(tube.size,2*viewScale/width,2*viewScale/height);
        gl.uniform1f(tube.power,brightness);
        gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_SHORT,0);
        gl.bindVertexArray(null);
        gl.disable(gl.DEPTH_TEST);
        gl.useProgram(blur.p);
        diffuse(solid,temp,1.8,0);
        diffuse(temp,bloom,0,1.8);
        diffuse(bloom,temp,6.5,0);
        diffuse(temp,spill,0,6.5);
        gl.useProgram(composite.p);
        setTarget(null);
        assign(composite.clean,solid.tex,0);
        assign(composite.glow,bloom.tex,1);
        assign(composite.ambient,spill.tex,2);
        gl.drawArrays(gl.TRIANGLES,0,3);
      }
    };
  }

  function vector(ctx) {
    // GPU-free fallback. Project and depth-sort the same cross-sections.
    return {
      shape() {}, resize() {},
      render(rotate) {
        const segments = [], points = [];
        for (let i=0;i<=240;i++) {
          const [x,y,z] = rotate(point(i/240));
          const scale = viewScale/(1-z*.106);
          points.push([width*.5+x*scale,height*.5-y*scale,z,scale*(form==='Strip'?.22:.41)]);
          if (!i) continue;
          const color=colors[Math.min(samples-1,Math.floor((i-1)/4))];
          const rgb=color.map(c=>Math.round(255*brightness*Math.pow(c/255,.58)));
          segments.push({a:points[i-1],b:points[i],rgb});
        }
        ctx.clearRect(0,0,width,height);
        segments.sort((a,b)=>a.a[2]-b.a[2]);
        ctx.lineCap='round';
        for (const pass of [0,1]) for (const {a,b,rgb} of segments) {
          const [x,y,,w]=a;
          ctx.beginPath();
          ctx.moveTo(x,y); ctx.lineTo(b[0],b[1]);
          if (!pass) {
            ctx.lineWidth=w*1.33;
            ctx.strokeStyle='rgba('+rgb.join(',')+',.032)';
          } else {
            const dx=b[0]-x,dy=b[1]-y,len=Math.hypot(dx,dy)||1;
            const nx=dy/len*w*.5,ny=-dx/len*w*.5;
            const grad = ctx.createLinearGradient(x-nx,y-ny,x+nx,y+ny);
            for (const [u,k,white] of [[0,.2,30],[.09,.7,10],[.16,1.3,24],[.25,.9,8],[.43,1.6,8],[.53,1.6,20],[.76,1.09,16],[.811,1.5,60],[.89,.7,13],[1,.36,20]]) {
              grad.addColorStop(u,'rgb('+rgb.map(c=>Math.round(c*k+white)).join(',')+')');
            }
            ctx.lineWidth=w;
            ctx.strokeStyle=grad;
          }
          ctx.stroke();
        }
      }
    };
  }
  function mount(force2d) {
    canvas = document.createElement('canvas');
    canvas.id = 'strip';
    canvas.setAttribute('aria-hidden','true');
    container.replaceChildren(canvas);
    const gl = !force2d && canvas.getContext('webgl2',{antialias:false,alpha:false,powerPreference:'low-power'});
    if (gl) {
      try { renderer = webgl(gl); }
      catch (e) { console.warn('WebGL unavailable, using the projected view.',e); return mount(true); }
      canvas.addEventListener('webglcontextlost', () => mount(true), {once:true});
    } else {
      renderer = vector(canvas.getContext('2d'));
    }
    renderer.shape();
    resize();
  }
  function resize() {
    const box=container.getBoundingClientRect();
    const d=Math.min(density,1480/Math.max(box.width,box.height,1));
    width=canvas.width=Math.max(1,Math.round(box.width*d));
    height=canvas.height=Math.max(1,Math.round(box.height*d));
    renderer.resize();
    if(colors) renderer.render(frame());
  }
  mount(false);
  new ResizeObserver(resize).observe(container);
  return {
    setForm(value) {
      form = value;
      theta = phi = 0;
      renderer.shape();
      renderer.render(frame());
    },
    orbit(yaw,pitch) {theta=yaw; phi=pitch; renderer.render(frame());},
    paint(values,power,t) {
      colors=values;
      brightness=Math.sqrt(power/35);
      progress=t;
      const now=performance.now();
      if(now-old>0 && now-old<280) {
        ticking++;
        if(now-old>68)slow++;
        if(ticking===24) {
          if(slow>13 && density>.7) { density=Math.max(.7,density*.77);resize(); }
          slow=ticking=0;
        }
      }
      old=now;
      renderer.render(frame());
    }
  };
}
