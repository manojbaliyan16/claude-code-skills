# Components

All styles are in `assets/base.css`. Do not add a second design. Use only the components a block needs.

## Page frame

```html
<div id="progress"></div>
<div id="topnav"><div class="wrap">
  <div class="brand">Subject <b>Name</b></div>
  <nav><a href="#first">First</a></nav>
</div></div>

<header class="hero"><div class="wrap">
  <span class="kicker"><span class="dot"></span> Lesson label</span>
  <h1 class="title">Promise with <em>stress</em>.</h1>
  <p class="lede">Two sentences.</p>
  <div class="hero-meta"><span class="chip">About N minutes</span></div>
  <div class="promise"><b>After this page you can</b><p>Outcomes.</p></div>
</div></header>

<section class="block reveal" id="first"><div class="wrap">
  <div class="sec-head accent"><div class="sec-num">1</div><div>
    <div class="sec-time">Block 1 · N min</div><h2>Heading with <em>stress</em></h2></div></div>
  <p class="big-p">Lead paragraph.</p>
</div></section>

<footer><div class="wrap"><p class="small">What is simulated, what was not run.</p></div></footer>
```

`sec-head` without `accent` gives a dark number square.

## Content

```html
<div class="flow"><div class="step"><div class="n">1</div><div><b>Title</b><p>Text.</p></div></div></div>

<div class="takeaways"><div class="tk"><div class="e">1</div><b>Title</b><p>Text.</p></div></div>

<div class="analogy teal"><div class="ico">ex</div><div><b>Example: title</b><p>Text.</p></div></div>
<!-- colours: teal blue gold purple pink -->

<div class="note"><div class="ico">!</div><div><b>Watch for this</b><p>Text.</p></div></div>

<div class="code"><div class="bar"><i class="r"></i><i class="y"></i><i class="g"></i><span>file.py</span></div><pre data-source="file.py">...</pre></div>
<!-- highlight spans: kw st fn cm nm. Escape < > & inside pre. A Copy button is added automatically. -->

<div class="term"><div class="tbar"><span>terminal</span></div><pre data-adapted="commands written from the README">...</pre></div>

<div class="arch">
  <div class="arch-box c1"><b>Input</b><small>label</small></div><div class="arch-arrow">&rarr;</div>
  <div class="arch-box c2"><b>Step</b><small>label</small></div>
</div>
<!-- colours c1 to c5 -->

<div class="timeline"><div class="tl-item"><span class="dot"></span><div class="yr">Year</div><b>Title</b><p>Text.</p></div></div>

<div class="def"><div class="lab">label</div><p>Text.</p></div>
```

## Tables, side by side, picker, stepper

```html
<div class="tbl-wrap"><table class="tbl"><tr><th>Item</th><th>What it does</th></tr><tr><td>...</td><td>...</td></tr></table></div>

<!-- before/after or several rankings: columns line up at the top and stack on a phone -->
<div class="cols"><div class="react-stage" id="before"></div><div class="react-stage" id="after"></div></div>

<!-- picker: show the real text as each option, never "First question" -->
<label class="lbl" for="q">Question</label><select class="text" id="q"><option value="0">...</option></select>

<!-- stepper: the forward button comes first and is not .ghost, so the end-state screenshot reaches the last step -->
<div class="row2"><button class="btn" id="next">Next step</button><button class="btn ghost" id="reset">Back to start</button></div>
<p class="stat" id="count"></p><div class="react-stage" id="stage"></div>
```

Every demo shows a first result on load. An SVG drawing needs larger text under
`@media (max-width:600px)`: the check fails text that renders under 8px.

## Simulator

Every `.sim` needs a unique `id` and at least one assertion in `tests.js`.

```html
<div class="sim" id="sim-name">
  <div class="sim-head"><div class="t"><span class="live">Try it</span> Title</div><div class="hint">what to do</div></div>
  <div class="sim-body">
    <label class="lbl" for="in">Label</label><input class="text" id="in">
    <div class="row2"><button class="btn" id="go">Run</button><button class="btn ghost" id="reset">Reset</button></div>
    <div class="react-stage" id="out"></div>
  </div>
</div>
```

Cards appended to a `react-stage`: `<div class="react-msg in thought"><div class="role">label</div><div>text</div></div>`, types `thought action obs answer`. Put user input in the page with `textContent`, not `innerHTML`.

```js
(function(){
  const $=id=>document.getElementById(id);
  $('go').addEventListener('click',()=>{ $('out').textContent='Got: '+$('in').value; });
})();
```

```js
// tests.js
set('#in','abc'); click('#go');
test('sim-name','echoes input',text('#out'),'Got: abc');
```
