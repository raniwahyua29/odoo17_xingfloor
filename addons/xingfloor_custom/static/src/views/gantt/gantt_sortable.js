/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { GanttRenderer } from "@web_gantt/gantt_renderer";
import { useService } from "@web/core/utils/hooks";

const { onMounted, onPatched, onWillStart } = owl;

patch(GanttRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.orm = useService("orm");
        this.userService = useService("user");

        this.driverOrderMap = new Map();
        this._rowOrder = [];
        this._orderInitialized = false;

        let draggedId = null;
        let draggedElement = null;
        let customGhost = null;
        let dragOffsetX = 0;
        let dragOffsetY = 0;
        let originalRect = null;
        let isDragging = false;
        let pointerId = null;

        this._currentTargetId = null;
        this._dropPosition = 'before';
        this.isCurrentUserAdmin = false;
        this._canDrag = false;

        let scrollRequest = null;
        let scrollVelocity = 0;

        const getScrollContainer = () =>
            document.querySelector('.o_content') ||
            document.querySelector('.o_gantt_renderer');

        const performScroll = () => {
            const container = getScrollContainer();
            if (container && scrollVelocity !== 0) {
                container.scrollTop += scrollVelocity;
                scrollRequest = requestAnimationFrame(performScroll);
            }
        };

        const stopEdgeScroll = () => {
            scrollVelocity = 0;
            if (scrollRequest) { cancelAnimationFrame(scrollRequest); scrollRequest = null; }
        };

        const updateEdgeScroll = (clientY) => {
            const threshold = 150;
            const maxSpeed = 35;
            let vel = 0;
            if (clientY < threshold)
                vel = -maxSpeed * ((threshold - clientY) / threshold);
            else if (window.innerHeight - clientY < threshold)
                vel = maxSpeed * ((clientY - (window.innerHeight - threshold)) / threshold);

            if (Math.abs(vel) > 2) {
                scrollVelocity = vel;
                if (!scrollRequest) scrollRequest = requestAnimationFrame(performScroll);
            } else {
                stopEdgeScroll();
            }
        };

        const clearHighlights = () => {
            this.rootRef.el.querySelectorAll('.o_gantt_row_header').forEach(r => {
                r.style.boxShadow = '';
                r.style.backgroundColor = '';
            });
        };

        const moveGhost = (clientX, clientY) => {
            if (!customGhost) return;
            const x = this._canDrag ? (clientX - dragOffsetX) : originalRect.left;
            const y = this._canDrag ? (clientY - dragOffsetY) : draggedElement.getBoundingClientRect().top;
            customGhost.style.left = x + 'px';
            customGhost.style.top = y + 'px';
        };

        const buildGhost = (row) => {
            originalRect = row.getBoundingClientRect();

            customGhost = document.createElement('div');
            customGhost.id = 'custom-animated-ghost';
            customGhost.style.cssText = `
                position:fixed; pointer-events:none; z-index:999999;
                width:${originalRect.width}px; height:${originalRect.height}px;
                left:${originalRect.left}px; top:${originalRect.top}px;
                transform:rotate(0deg) scale(1);
                transition:transform 0.8s cubic-bezier(0.34,1.56,0.64,1),
                           box-shadow 0.3s ease, opacity 0.3s ease;`;

            const clone = row.cloneNode(true);
            clone.style.cssText += ';position:absolute;top:0;left:0;width:100%;height:100%;margin:0;grid-row:auto;grid-column:auto;';
            clone.querySelectorAll('*').forEach(el => {
                if (el.textContent?.includes('h /') && el.textContent?.includes('%'))
                    el.style.visibility = 'hidden';
            });

            if (this._canDrag) {
                clone.style.backgroundColor = window.getComputedStyle(row).backgroundColor || '#fff';
                clone.style.border = '2px solid #b779a7';
            } else {
                clone.style.opacity = '0.8';
                clone.style.backgroundColor = 'rgba(220,220,220,1)';
                const lock = document.createElement('i');
                lock.className = 'fa fa-lock';
                lock.style.cssText = 'position:absolute;right:15px;top:50%;transform:translateY(-50%);font-size:18px;color:#000;';
                clone.appendChild(lock);
            }

            customGhost.appendChild(clone);
            document.body.appendChild(customGhost);

            requestAnimationFrame(() => {
                if (customGhost) {
                    customGhost.style.transform = 'rotate(3deg) scale(1.02)';
                    customGhost.style.boxShadow = '5px 10px 20px rgba(0,0,0,0.2)';
                }
            });
        };

        const destroyGhost = () => {
            if (!customGhost) return;
            customGhost.style.transform = 'rotate(0deg) scale(1)';
            customGhost.style.opacity = '0';
            const g = customGhost;
            setTimeout(() => g?.parentNode?.removeChild(g), 300);
            customGhost = null;
        };

        const onPointerDown = (e) => {
            if (e.button !== 0) return;
            const row = e.target.closest('.o_gantt_row_header:not(.o_gantt_group)');
            if (!row) return;

            row.setPointerCapture(e.pointerId);
            pointerId = e.pointerId;

            draggedElement = row;
            originalRect = row.getBoundingClientRect();
            dragOffsetX = e.clientX - originalRect.left;
            dragOffsetY = e.clientY - originalRect.top;

            try {
                const rowData = JSON.parse(row.getAttribute('data-row-id'));
                const resData = rowData[0].resource_id;
                draggedId = Array.isArray(resData) ? parseInt(resData[0]) : parseInt(resData);
                this._canDrag = !!draggedId && this.isCurrentUserAdmin;
            } catch {
                draggedId = null;
                this._canDrag = false;
            }

            isDragging = true;
            buildGhost(row);
            row.style.opacity = '0.3';

            e.preventDefault();
        };

        const onPointerMove = (e) => {
            if (!isDragging) return;

            moveGhost(e.clientX, e.clientY);

            if (this._canDrag) {
                updateEdgeScroll(e.clientY);

                if (customGhost) customGhost.style.pointerEvents = 'none';
                const el = document.elementFromPoint(e.clientX, e.clientY);
                if (customGhost) customGhost.style.pointerEvents = 'none';

                const target = el?.closest('.o_gantt_row_header');
                if (target && target !== draggedElement && !target.classList.contains('o_gantt_group')) {
                    let hoveredId = null;
                    try {
                        const rowData = JSON.parse(target.getAttribute('data-row-id'));
                        const resData = rowData[0].resource_id;
                        hoveredId = Array.isArray(resData) ? parseInt(resData[0]) : parseInt(resData);
                    } catch { hoveredId = null; }

                    if (hoveredId) {
                        clearHighlights();
                        this._currentTargetId = hoveredId;

                        const rect = target.getBoundingClientRect();
                        if (e.clientY < rect.top + rect.height / 2) {
                            target.style.boxShadow = 'inset 0 4px 0 0 #00A0BD';
                            this._dropPosition = 'before';
                        } else {
                            target.style.boxShadow = 'inset 0 -4px 0 0 #00A0BD';
                            this._dropPosition = 'after';
                        }
                    }
                }
            }
        };

        const onPointerUp = async (e) => {
            if (!isDragging) return;
            isDragging = false;
            stopEdgeScroll();
            clearHighlights();
            destroyGhost();

            if (draggedElement) draggedElement.style.opacity = '1';

            if (this._canDrag && draggedId && this._currentTargetId) {
                const fromIdx = this._rowOrder.indexOf(draggedId);
                const toIdx = this._rowOrder.indexOf(this._currentTargetId);

                if (fromIdx !== -1 && toIdx !== -1) {
                    this._rowOrder.splice(fromIdx, 1);
                    let insertIdx = this._dropPosition === 'after'
                        ? (fromIdx < toIdx ? toIdx : toIdx + 1)
                        : (fromIdx < toIdx ? toIdx - 1 : toIdx);
                    this._rowOrder.splice(insertIdx, 0, draggedId);
                    await this._saveNewOrder();
                }
            }

            draggedId = null;
            draggedElement = null;
            this._currentTargetId = null;
            pointerId = null;
        };

        onWillStart(async () => {
            try {
                const uid = this.userService.userId;
                const userRec = await this.orm.read('res.users', [uid], ['xf_user_type_ids']);
                if (userRec?.length > 0 && userRec[0].xf_user_type_ids?.length > 0) {
                    const types = await this.orm.read('xf.user.type', userRec[0].xf_user_type_ids, ['type']);
                    this.isCurrentUserAdmin = types.some(t => t.type === 'admin');
                }
            } catch (e) {
                this.isCurrentUserAdmin = false;
            }
            await this._fetchDriverSequence();
            if (this.driverOrderMap.size > 0) this.computeDerivedParams();
        });

        const injectHandles = () => {
            const rows = this.rootRef.el.querySelectorAll('.o_gantt_row_header:not(.o_gantt_group)');
            rows.forEach((rowEl) => {
                if (rowEl.dataset.pointerBound) return;
                rowEl.dataset.pointerBound = '1';

                rowEl.addEventListener('pointerdown', onPointerDown);
                rowEl.addEventListener('pointermove', onPointerMove);
                rowEl.addEventListener('pointerup', onPointerUp);
                rowEl.addEventListener('pointercancel', onPointerUp);

                const titleEl = rowEl.querySelector('.o_gantt_row_title');
                if (titleEl && !titleEl.querySelector('.o_gantt_row_drag_handle')) {
                    const handleSpan = document.createElement('span');
                    handleSpan.className = 'o_gantt_row_drag_handle me-2';
                    handleSpan.style.cssText = 'cursor:grab;color:#714B67;font-size:14px;';
                    handleSpan.innerHTML = '<i class="fa fa-bars"></i>';
                    titleEl.prepend(handleSpan);
                }
            });
        };

        onMounted(() => {
            injectHandles();
            const rows = this.model.data.rows || [];
            this._rowOrder = rows.filter(r => r.resId).map(r => parseInt(r.resId));
        });

        onPatched(() => injectHandles());
    },

    // ─── Sisanya tidak berubah ─────────────────────────────────────────────
    async _fetchDriverSequence() {
        try {
            const res = await this.orm.searchRead('resource.resource', [], ['id', 'sequence'], { order: 'sequence asc, id asc' });
            this.driverOrderMap.clear();
            res.forEach((r, i) => this.driverOrderMap.set(parseInt(r.id), i));
        } catch (e) {
            console.error('[DB_ERROR] Fetch sequence failed:', e);
        }
    },

    computeDerivedParams() {
        const meta = this.model.metaData;
        const isDriver = meta?.groupedBy?.includes('resource_id') || meta?.groupBy?.includes('resource_id');
        if (isDriver && this.driverOrderMap?.size > 0 && this.model.data?.rows) {
            this.model.data.rows.sort((a, b) => {
                if (!a.resId) return -1;
                if (!b.resId) return 1;
                return (this.driverOrderMap.get(parseInt(a.resId)) ?? 9999) -
                    (this.driverOrderMap.get(parseInt(b.resId)) ?? 9999);
            });
        }
        super.computeDerivedParams(...arguments);
    },

    async _saveNewOrder() {
        const ids = this._rowOrder;
        if (!ids?.length) return;
        try {
            await this.orm.call('resource.resource', 'reorder_resources_by_ids', [ids]);
            ids.forEach((id, i) => this.driverOrderMap.set(id, i));
            if (this.model.fetchData) await this.model.fetchData();
            this.computeDerivedParams();
            this.render();
        } catch (e) {
            window.location.reload();
        }
    }
});