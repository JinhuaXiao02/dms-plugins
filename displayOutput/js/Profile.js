.pragma library

// Extracted from the MIT-licensed displayOutput service. See ../LICENSE.
function stepsEnable(steps, name) {
    return steps.some(st => {
        if (!st.exec)
            return false;
        const text = st.exec.join(" ");
        return text.indexOf('output = "' + name + '", disabled = false') >= 0 // Hyprland
            || (st.exec.indexOf(name) >= 0 && st.exec[st.exec.length - 1] === "on"); // niri
    });
}

// niri: positions for a profile whose outputs `names` were just switched
// on, without overlaps: the remembered layout when every lit output has a
// spot in it, otherwise the new outputs go right of the others.
function placeInProfile(outputs, names, idOf, monitors, layoutHome) {
    const lit = monitors.filter(m => outputs[idOf(m)] && !outputs[idOf(m)].disabled);
    const size = m => {
        const cfg = outputs[idOf(m)];
        const mm = /^(\d+)x(\d+)/.exec(cfg.mode || "") || [0, m.width || (m.modes[0] || {}).width || 0, m.height || (m.modes[0] || {}).height || 0];
        const rot = /90|270/.test(String(cfg.transform || ""));
        const sc = cfg.scale || 1;
        return { w: Math.round((rot ? +mm[2] : +mm[1]) / sc), h: Math.round((rot ? +mm[1] : +mm[2]) / sc) };
    };
    if (lit.every(m => layoutHome && layoutHome[m.name])) {
        const minX = Math.min.apply(null, lit.map(m => layoutHome[m.name].x));
        const minY = Math.min.apply(null, lit.map(m => layoutHome[m.name].y));
        lit.forEach(m => outputs[idOf(m)].position = { x: layoutHome[m.name].x - minX, y: layoutHome[m.name].y - minY });
        return;
    }
    let right = 0;
    lit.filter(m => names.indexOf(m.name) < 0).forEach(m => {
        const p = outputs[idOf(m)].position || { x: 0 };
        right = Math.max(right, p.x + size(m).w);
    });
    lit.filter(m => names.indexOf(m.name) >= 0).forEach(m => {
        outputs[idOf(m)].position = { x: right, y: 0 };
        right += size(m).w;
    });
}
