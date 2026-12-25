// Returns everything on the screen that a finger could tap, with its place and its state.
() => {
  const TAPPABLE = 'button,summary,[role=button],[role=tab],[aria-expanded],label[for],a[href^="#"],'
    + 'input[type=radio],input[type=checkbox]';
  // Never tapped: these could buy, send, delete or sign out. English and Arabic.
  const RISKY = new RegExp('buy|pay|order|check ?out|add to|cart|delete|remove|send|submit|subscribe|log ?out|sign'
    + '|confirm|book|apply|download|اشتري|اطلب|اضف|أضف|السلة|ادفع|احذف|ارسل|أرسل|تأكيد', 'i');
  const CLOSES = /close|dismiss|اغلاق|إغلاق/i;
  const CROSS = /^[×✕✖x]$/i;

  const isUsable = (element, box) => {
    const style = getComputedStyle(element);
    return box.width >= 4 && box.height >= 4
      && style.visibility !== 'hidden' && style.display !== 'none' && +style.opacity >= 0.1
      && !element.disabled && !element.closest('[inert],[aria-hidden=true]')
      && box.top >= 0 && box.bottom <= innerHeight && box.left >= 0 && box.right <= innerWidth;
  };

  // What a tap in the middle would hit instead of the element, or null when the way is free.
  const coverOf = (element, x, y) => {
    const hit = document.elementFromPoint(x, y);
    if (!hit || element.contains(hit)) return null;
    if (hit.contains(element) && !hit.matches('dialog,[role=dialog]')) return null;
    const label = hit.closest('label');
    if (label && label.control === element) return null;
    if (element.control && (element.control === hit || element.parentElement.contains(hit))) return null;
    return __feel.name(hit);
  };

  const found = [];
  for (const element of document.querySelectorAll(TAPPABLE)) {
    const box = element.getBoundingClientRect();
    if (!isUsable(element, box)) continue;
    const name = __feel.name(element);
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    found.push({
      name, x, y,
      width: box.width,
      height: box.height,
      risky: RISKY.test(name) || (element.type === 'submit' && !!element.form),
      cover: coverOf(element, x, y),
      closes: CLOSES.test(name) || CROSS.test((element.innerText || '').trim()),
    });
  }
  return found;
}
