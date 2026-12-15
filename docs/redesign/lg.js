const LOGO={'연합뉴스':'yna_co_kr','한겨레':'hani_co_kr','문화일보':'munhwa_com','서울신문':'seoul_co_kr','세계일보':'segye_com','매일경제':'mk_co_kr','조선일보':'chosun_com','동아일보':'donga_com'};
function lg(p){return LOGO[p]?`<span class=lg><img src=img/press_${LOGO[p]}.webp></span>`:`<span class="lg ini">${p[0]}</span>`}
function stk(a){return `<span class=stk>${a.map(lg).join('')}</span>`}
