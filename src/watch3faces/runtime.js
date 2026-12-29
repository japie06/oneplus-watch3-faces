// The low-power chip runs this script to draw the face. The build fills in FACE_NAME and FACE_DATA.
// Written for the chip's small, old JavaScript: no arrow functions, no let, few array functions.
// All widths in FACE_DATA are in tenths of a pixel.
var face = {
    name: FACE_NAME,
    data: FACE_DATA,

    // the chip calls it "onDestory"
    onDestory: function(event)
    {
        return 0;
    },

    onEvent: function(event)
    {
        switch (event) {
            case WindowEvent.winTop:
            case WindowEvent.winResume:
            case WindowEvent.winReenter:
            case WindowEvent.winRepaint:
            case WindowEvent.timeChange:
            case WindowEvent.minTimeout:
            case WindowEvent.secTimeout:
                this.draw(false);
                break;
        }
        return 0;
    },

    onCreate: function(par, width, height)
    {
        this.page = this.box(par, 0, 0, width, height, 0, 0x000000);
        this.info = Watchface();
        if (this.data.alwaysOn) {
            ImageRelativePath("../");
        }
        var items = this.data.items;
        for (var i = 0; i < items.length; i++) {
            this.create(items[i]);
        }
        this.draw(true);
        return this.page;
    },

    box: function(par, x, y, w, h, radius, color)
    {
        var view = View(par, x, y, w, h);
        view.setLocalStyle({
            'main:default': {
                'bg-color': color,
                'border-side': 0x00,
                'radius': radius,
                'pad-all': 0,
            }
        });
        return view;
    },

    picture: function(id, x, y, color)
    {
        var image = Image(this.page, id, x, y);
        image.setColor(color[0], color[1], color[2]);
        return image;
    },

    create: function(item)
    {
        var i, j, part;
        if (item.type == 'box') {
            this.box(this.page, item.x, item.y, item.w, item.h, item.radius, item.color);
        } else if (item.type == 'time') {
            item.high = this.picture(item.pics[0], item.x, item.y, item.color);
            item.low = this.picture(item.pics[0], item.x + item.cell, item.y, item.color);
        } else {
            item.key = '';
            for (i = 0; i < item.parts.length; i++) {
                part = item.parts[i];
                part.slots = new Array(part.count);
                for (j = 0; j < part.count; j++) {
                    part.slots[j] = this.picture(part.pics[0], 0, part.y, part.colors ? part.colors[j] : part.color);
                    part.slots[j].visible = false;
                }
            }
        }
    },

    draw: function(first)
    {
        var items = this.data.items, flag = this.info.updataFlag, i, item;
        for (i = 0; i < items.length; i++) {
            item = items[i];
            if (item.type == 'time') {
                this.drawTime(item);
            } else if (item.type == 'row') {
                if (first || !item.updates || (this.updateMask(item) & flag)) {
                    this.drawRow(item);
                }
            }
        }
        if (this.data.alwaysOn) {
            this.shift();
        }
    },

    // Moves the always-on face a few pixels every minute, in a diamond, against burn-in.
    shift: function()
    {
        var m = this.info.min, a = m % 20 - 10, b = (m + 5) % 20 - 10;
        this.page.x = (a < 0 ? -a : a) - 5;
        this.page.y = (b < 0 ? -b : b) - 5;
    },

    updateMask: function(item)
    {
        if (item.mask === undefined) {
            item.mask = 0;
            for (var i = 0; i < item.updates.length; i++) {
                item.mask = item.mask | WatchfaceUpdata[item.updates[i]];
            }
        }
        return item.mask;
    },

    drawTime: function(item)
    {
        var n = (item.part == 'hour') ? this.hour() : (item.part == 'minute') ? this.info.min : this.info.sec;
        if (n === item.now) {
            return;
        }
        item.now = n;
        item.high.setPic(item.pics[(n / 10) << 0]);
        item.low.setPic(item.pics[n % 10]);
    },

    hour: function()
    {
        if (this.data.clock == '24') {
            return this.info.hour24H;
        }
        if (this.data.clock == '12') {
            return (this.info.hour24H + 11) % 12 + 1;
        }
        return this.info.hour;
    },

    // the text a value shows now; "d" stands for the degree sign
    value: function(source)
    {
        var v = this.info;
        if (source == 'steps') { return this.limit(v.steps, 99999); }
        if (source == 'heart_rate') { return (v.heart < 10) ? '--' : this.limit(v.heart, 999); }
        if (source == 'calories') { return this.limit(v.calorie, 9999); }
        if (source == 'uv') { return (v.uvRay == 0xFFFF) ? '--' : this.limit(v.uvRay, 99); }
        if (source == 'battery') { return this.limit(v.battery, 100) + '%'; }
        if (source == 'notifications') { return this.limit(v.notify, 99); }
        if (source == 'temperature') { return (v.temperature == 0xFFFF) ? '--' : v.temperature.toString() + 'd'; }
        if (source == 'day') { return v.day.toString(); }
        if (source == 'sun') { return this.nextSun(); }
        return '';
    },

    limit: function(n, max)
    {
        return ((n > max) ? max : n).toString();
    },

    nextSun: function()
    {
        var rise = this.info.sunRiseTime, set = this.info.sunSetTime, now = this.info.hour24H * 60 + this.info.min;
        if (rise < 0 || set <= rise || set >= 1440) {
            return '--';
        }
        var next = (now >= rise && now < set) ? set : rise, h = (next / 60) << 0, m = next % 60;
        return (h < 10 ? '0' : '') + h.toString() + ':' + (m < 10 ? '0' : '') + m.toString();
    },

    // which weather picture to show; -1 = none
    weather: function()
    {
        var id = this.info.weatherID, rise = this.info.sunRiseTime, set = this.info.sunSetTime;
        var now = this.info.hour24H * 60 + this.info.min, codes = this.data.weatherCodes, i;
        if (this.info.temperature == 0xFFFF) {
            return -1;
        }
        if (rise < 0 || set < 0) {
            rise = 360;
            set = 1080;
        }
        for (i = 0; i < codes.length; i++) {
            if (id >= codes[i][0] && id <= codes[i][1]) {
                return (now >= rise && now <= set) ? codes[i][2] : codes[i][3];
            }
        }
        return -1;
    },

    glyph: function(part, ch)
    {
        for (var i = 0; i < part.chars.length; i++) {
            if (part.chars.charAt(i) == ch) {
                return i;
            }
        }
        return 0;
    },

    drawRow: function(row)
    {
        var i, j, k, part, x, key = '', width = 0;
        for (i = 0; i < row.parts.length; i++) {
            part = row.parts[i];
            if (part.kind == 'value') {
                part.now = this.value(part.source);
            } else if (part.kind == 'weekday') {
                part.now = this.info.week;
            } else if (part.kind == 'month') {
                part.now = this.info.month - 1;
            } else if (part.kind == 'weather') {
                part.now = this.weather();
            } else {
                part.now = 0;
            }
            key = key + part.now + '|';
        }
        if (key == row.key) {
            return;
        }
        row.key = key;
        for (i = 0; i < row.parts.length; i++) {
            part = row.parts[i];
            part.width = 0;
            if (part.kind == 'value') {
                for (j = 0; j < part.now.length; j++) {
                    part.width += part.adv[this.glyph(part, part.now.charAt(j))];
                }
            } else if (part.now >= 0) {
                part.width = part.adv[part.kind == 'weather' ? 0 : part.now];
            }
            if (part.width > 0) {
                part.width += part.gap;
            }
            width += part.width;
        }
        x = row.x * 10;
        if (row.align == 'center') {
            x -= width / 2;
        } else if (row.align == 'right') {
            x -= width;
        }
        for (i = 0; i < row.parts.length; i++) {
            part = row.parts[i];
            if (part.kind == 'value') {
                var at = x;
                for (j = 0; j < part.count; j++) {
                    if (j < part.now.length) {
                        k = this.glyph(part, part.now.charAt(j));
                        this.show(part, j, part.pics[k], at);
                        at += part.adv[k];
                    } else {
                        part.slots[j].visible = false;
                    }
                }
            } else {
                for (j = 0; j < part.count; j++) {
                    k = (part.now < 0) ? -1 : (part.layers ? part.layers[j][part.now] : part.pics[part.now]);
                    if (k >= 0) {
                        this.show(part, j, k, x);
                    } else {
                        part.slots[j].visible = false;
                    }
                }
            }
            x += part.width;
        }
    },

    show: function(part, slot, pic, x)
    {
        part.slots[slot].setPic(pic);
        part.slots[slot].x = (((x + 5) / 10) << 0) - part.ox;
        part.slots[slot].visible = true;
    }
};

!subwm.registerSubWindow(face);
face = null;
