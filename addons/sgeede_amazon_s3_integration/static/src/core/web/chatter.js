/** @odoo-module */

import { Chatter } from "@mail/core/web/chatter";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import {
    Component,
    markup,
    onMounted,
    onWillUpdateProps,
    useChildSubEnv,
    useEffect,
    useRef,
    useState,
    onPatched
} from "@odoo/owl";

patch(Chatter.prototype, {
    setup() {
        super.setup();
        this.sgeede_amazon_storage_files = [];
        this.state = useState({
            composerType: false,
            isAttachmentBoxOpened: this.props.isAttachmentBoxVisibleInitially,
            jumpThreadPresent: 0,
            showActivities: true,
            showAttachmentLoading: false,
            /** @type {import("models").Thread} */
            thread: undefined,
            isSearchOpen: false,
            isAmazonS3FilesVisible: false,
            isShowAmazonS3Button: false,
            sgeedeAmazonStorageFiles: [],
            previousModel: null,
            previousResId: null,
            s3PreviewFile: null,
            s3PreviewFileId: null, // <-- add this line
        });
        this.previewModalRef = useRef("s3-preview-modal");
        this.fileInputRef = useRef("s3-upload-file-input");

        const { model, resId } = this.getUrlModelAndResId();
        this.state.isShowAmazonS3Button = !!(model && resId);
        this.state.isAmazonS3FilesVisible = false;

        // Only react to model/id changes, and stop if either is missing
        if (typeof window !== "undefined") {
            let lastModel = model;
            let lastResId = resId;
            this.s3MutationObserver = new MutationObserver(() => {
                const { model: newModel, resId: newResId } = this.getUrlModelAndResId();
                if (newModel !== lastModel || newResId !== lastResId) {
                    lastModel = newModel;
                    lastResId = newResId;
                    if (!newModel || !newResId) {
                        this.state.isShowAmazonS3Button = false;
                        this.state.isAmazonS3FilesVisible = false;
                        this.state.sgeedeAmazonStorageFiles = [];
                        // After hiding, do not react to further mutations until model/id is set again
                        lastModel = null;
                        lastResId = null;
                    } else {
                        this.state.isShowAmazonS3Button = true;
                        // Optionally: this.sgeedeGetAmazonStorageFiles();
                    }
                }
            });
            this.s3MutationObserver.observe(document.body, { childList: true, subtree: true });
        }

        onPatched(() => {
            this.handlePageChanges();
        });
    },

    /**
     * Extracts the model and resId from the current URL hash.
     */
    getUrlModelAndResId() {
        let hash = window.location.hash.substring(1);
        const hashParams = new URLSearchParams(hash);
        const model = hashParams.get("model");
        const resId = hashParams.get("id");
        return { model, resId };
    },

    /**
     * Fetch Amazon S3 files associated with the current model and resId.
     */
    async sgeedeGetAmazonStorageFiles() { 
        this.fetchS3ObjectsViaController();
    },

    /**
     * Fetch Amazon S3 files using the custom controller route.
     */
    async fetchS3ObjectsViaController() {
        const { model, resId } = this.getUrlModelAndResId();
        const resIdInt = parseInt(resId, 10);
        if (!model || isNaN(resIdInt) || resIdInt <= 0) {
            this.state.sgeedeAmazonStorageFiles = [];
            return;
        }
        const resp = await fetch('/sgeede_amazon_s3/get_objects', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Requested-With': 'XMLHttpRequest'
            },
            body: JSON.stringify({ res_model: model, res_id: resIdInt }),
            credentials: 'same-origin'
        });
        const data = await resp.json();

        // Handle both direct array and wrapped response
        const objects = Array.isArray(data) ? data : (data.result || []);
        
        this.state.sgeedeAmazonStorageFiles = objects.map(file => {
            return {
                id: file.id,
                name: file.name,
                url: file.presigned_url,
                mimetype: file.mime_type,
                file_size: file.file_size,
                create_uid: file.create_uid || "",
                create_date: file.create_date || "",
                readonly: file.readonly || false,
            };
        });
    },

    /**
     * Listen for changes in the content of the page to determine if the Amazon S3 button should be shown.
     */
    handlePageChanges() {
        const { model, resId } = this.getUrlModelAndResId();

        // Always hide S3 button and box if model or id is missing
        if (!model || !resId) {
            this.state.isShowAmazonS3Button = false;
            this.state.isAmazonS3FilesVisible = false;
            this.state.sgeedeAmazonStorageFiles = [];
        } else if (this.state.previousModel !== model || this.state.previousResId !== resId) {
            this.state.isShowAmazonS3Button = true;
            this.sgeedeGetAmazonStorageFiles();
        }

        this.state.previousModel = model;
        this.state.previousResId = resId;
    },

    /**
     * Toggle the visibility of Amazon S3 files in the chatter.
     */
    toggleAmazonS3Files() {
        this.state.isAmazonS3FilesVisible = !this.state.isAmazonS3FilesVisible;
    },

    /**
     * Open S3 file: preview image/video, or download otherwise.
     * Handles both direct call and event from sidebar button.
     */
    openAmazonS3File(fileOrEvent) {
        let file = fileOrEvent;
        // If called from sidebar button, fileOrEvent is an event
        if (fileOrEvent && fileOrEvent.target && fileOrEvent.target.dataset && fileOrEvent.target.dataset.fileId) {
            const fileId = parseInt(fileOrEvent.target.dataset.fileId, 10);
            file = this.state.sgeedeAmazonStorageFiles.find(f => f.id === fileId);
            fileOrEvent.preventDefault && fileOrEvent.preventDefault();
        }
        if (!file || !file.url) return;
        // Always set s3PreviewFileId to file.id
        this.state.s3PreviewFileId = file.id;
        this.state.s3PreviewFile = {
            ...file,
            mimetype: file.mimetype || "",
        };
    },

    /**
     * Close the preview modal.
     */
    closeAmazonS3Preview() {
        this.state.s3PreviewFile = null;
        this.state.s3PreviewFileId = null; // <-- reset active file id
    },

    /**
     * Unified progress container for both download and upload.
     */
    getOrCreateS3TransferContainer() {
        let container = document.getElementById('s3-transfer-container');
        let header;
        let cancelAllBtn;
        if (!container) {
            container = document.createElement('div');
            container.id = 's3-transfer-container';
            container.style.position = 'fixed';
            container.style.right = '24px';
            container.style.bottom = '24px';
            container.style.zIndex = '99999';
            container.style.background = '#fff';
            container.style.borderRadius = '10px';
            container.style.boxShadow = '0 2px 16px rgba(0,0,0,0.18)';
            container.style.minWidth = '340px';
            container.style.maxWidth = '420px';
            container.style.width = '420px';
            container.style.padding = '0 18px 0 18px';
            container.style.display = 'flex';
            container.style.flexDirection = 'column';
            container.style.gap = '0';
            container.style.transition = 'max-height 0.2s';
            container.dataset.minimized = "0";

            // Header with minimize and cancel all button
            header = document.createElement('div');
            header.style.display = 'flex';
            header.style.alignItems = 'center';
            header.style.justifyContent = 'space-between';
            header.style.height = '38px';
            header.style.padding = '0';
            header.style.margin = '0 -18px 0 -18px';
            header.style.borderBottom = '1px solid #f1f3f7';
            header.style.background = 'transparent';
            header.style.userSelect = 'none';

            // Title with count
            const title = document.createElement('span');
            title.className = 's3-transfer-header-title';
            title.textContent = 'Transfers (1)';
            title.style.fontWeight = '600';
            title.style.fontSize = '1rem';
            title.style.color = '#222';
            title.style.marginLeft = '18px';
            title.style.letterSpacing = '0.01em';

            // Cancel All button
            cancelAllBtn = document.createElement('button');
            cancelAllBtn.type = 'button';
            cancelAllBtn.title = 'Cancel All';
            cancelAllBtn.textContent = 'Cancel All';
            cancelAllBtn.className = 's3-transfer-cancel-all-btn';
            cancelAllBtn.style.background = 'none';
            cancelAllBtn.style.border = 'none';
            cancelAllBtn.style.color = '#d9534f';
            cancelAllBtn.style.fontWeight = '500';
            cancelAllBtn.style.fontSize = '0.98rem';
            cancelAllBtn.style.cursor = 'pointer';
            cancelAllBtn.style.padding = '0 10px';
            cancelAllBtn.style.marginRight = '8px';
            cancelAllBtn.style.height = '28px';
            cancelAllBtn.style.borderRadius = '6px';
            cancelAllBtn.style.transition = 'background 0.15s';
            cancelAllBtn.onmouseover = function() { this.style.background = '#fbeaea'; };
            cancelAllBtn.onmouseout = function() { this.style.background = 'none'; };
            cancelAllBtn.onclick = async function(e) {
                e.stopPropagation();
                e.preventDefault();

                // Abort all tracked controllers
                if (container._s3AbortControllers) {
                    // --- S3 DELETE for uploads at 100% ---
                    const deletePromises = [];
                    Object.entries(container._s3AbortControllers).forEach(([uid, ctrl]) => {
                        // Find the row for this uid
                        const row = document.getElementById(uid + '-row');
                        if (row && row.dataset.transferType === 'upload') {
                            const inner = row.querySelector(`#${uid}-progress-inner`);
                            // If upload is 100%, try to delete from S3
                            if (inner && inner.style.width === "100%") {
                                // Try to get object_name from row (store it as a property if needed)
                                const uploadedObjectName = row._uploadedObjectName;
                                if (uploadedObjectName) {
                                    deletePromises.push(
                                        fetch('/sgeede_amazon_s3/delete_object', {
                                            method: 'POST',
                                            headers: {
                                                'Content-Type': 'application/json',
                                                'X-Requested-With': 'XMLHttpRequest'
                                            },
                                            body: JSON.stringify({ object_id: null, object_name: uploadedObjectName }),
                                            credentials: 'same-origin'
                                        }).catch(() => {})
                                    );
                                }
                            }
                        }
                        try { ctrl.abort(); } catch {}
                    });
                    container._s3AbortControllers = {};
                    // Wait for all deletes to finish (fire and forget)
                    Promise.all(deletePromises);
                }

                // Force remove ALL transfer rows (including error rows)
                Array.from(container.children).forEach(child => {
                    if (child !== header && child.dataset && child.dataset.transferType) {
                        child.parentNode.removeChild(child);
                    }
                });
                
                // If only header remains, remove entire container
                if (container.childElementCount <= 1) {
                    if (container.parentNode) {
                        container.parentNode.removeChild(container);
                    }
                } else {
                    // Update header count
                    const titleEl = header.querySelector('.s3-transfer-header-title');
                    if (titleEl) {
                        titleEl.textContent = 'Transfers (0)';
                    }
                }
            };

            const minimizeBtn = document.createElement('button');
            minimizeBtn.type = 'button';
            minimizeBtn.title = 'Minimize';
            minimizeBtn.style.background = 'none';
            minimizeBtn.style.border = 'none';
            minimizeBtn.style.color = '#888';
            minimizeBtn.style.fontSize = '1.2rem';
            minimizeBtn.style.cursor = 'pointer';
            minimizeBtn.style.padding = '0';
            minimizeBtn.style.borderRadius = '50%';
            minimizeBtn.style.width = '28px';
            minimizeBtn.style.height = '28px';
            minimizeBtn.style.display = 'flex';
            minimizeBtn.style.alignItems = 'center';
            minimizeBtn.style.justifyContent = 'center';
            minimizeBtn.style.transition = 'background 0.15s';
            minimizeBtn.style.marginRight = '12px';
            minimizeBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 18 18"><rect x="4" y="8" width="10" height="2" rx="1" fill="#888"/></svg>`;
            minimizeBtn.onmouseover = function() { this.style.background = '#eee'; };
            minimizeBtn.onmouseout = function() { this.style.background = 'none'; };
            minimizeBtn.onclick = function(e) {
                e.stopPropagation();
                e.preventDefault();
                if (container.dataset.minimized === "1") {
                    container.dataset.minimized = "0";
                    container.style.maxHeight = '';
                    Array.from(container.children).forEach(child => {
                        if (child !== header) {
                            child.style.display = 'flex';
                        }
                    });
                } else {
                    container.dataset.minimized = "1";
                    container.style.maxHeight = '54px';
                    Array.from(container.children).forEach(child => {
                        if (child !== header) {
                            child.style.display = 'none';
                        }
                    });
                }
            };

            // Right button group
            const rightGroup = document.createElement('span');
            rightGroup.style.display = 'flex';
            rightGroup.style.alignItems = 'center';
            rightGroup.appendChild(cancelAllBtn);
            rightGroup.appendChild(minimizeBtn);

            header.appendChild(title);
            header.appendChild(rightGroup);
            container.appendChild(header);

            document.body.appendChild(container);
        } else {
            header = Array.from(container.children).find(
                child => child.nodeType === 1 && child.style && child.style.justifyContent === 'space-between'
            );
        }

        // --- Fix: Track all abort controllers for cancel/cancel all ---
        if (!container._s3AbortControllers) {
            container._s3AbortControllers = {};
        }

        // Attach updateLastRowBorder to container for cancelAllBtn fallback
        container.updateLastRowBorder = () => this.updateS3TransferLastRowBorder(container, header);

        // Save minimized state for use when adding new rows
        container._isMinimized = container.dataset.minimized === "1";

        return { container, header };
    },

    /**
     * Helper to update the header count (only total, no breakdown).
     */
    updateS3TransferHeaderCount(container, header) {
        if (!header) return;
        const rows = Array.from(container.children).filter(child => child !== header);
        const total = rows.length;
        const titleEl = header.querySelector('.s3-transfer-header-title');
        if (titleEl) {
            titleEl.textContent = `Transfers (${total})`;
        }
    },

    /**
     * Helper to update the last row's border and remove container if empty.
     */
    updateS3TransferLastRowBorder(container, header) {
        if (!container || !container.parentNode) return; // Add safety check
        
        Array.from(container.children).forEach((child, idx, arr) => {
            if (child !== header) {
                child.style.borderBottom = (idx === arr.length - 1) ? 'none' : '1px solid #f1f3f7';
            }
        });
        if (
            container.childElementCount === 1 &&
            container.firstChild === header &&
            container.parentNode
        ) {
            container.parentNode.removeChild(container);
        }
        this.updateS3TransferHeaderCount(container, header);
    },

    /**
     * Download the given S3 file immediately, with modal progress bar.
     */
    async onClickDownload(attachment, ev, retryUid) {
        if (ev) {
            ev.stopPropagation();
            ev.preventDefault();
        }
        if (!attachment || !attachment.url) return;

        // Show notification if called from preview topbar (ev is undefined or not a MouseEvent)
        if (!ev || typeof ev.stopPropagation !== "function") {
            // Notification with a bit of color (light blue background)
            let notif = document.createElement('div');
            notif.textContent = "Download is running in the background";
            notif.style.position = 'fixed';
            notif.style.top = '32px';
            notif.style.right = '32px';
            notif.style.background = '#eaf4ff';
            notif.style.color = '#1766b3';
            notif.style.padding = '13px 26px 13px 20px';
            notif.style.borderRadius = '8px';
            notif.style.fontSize = '1.05rem';
            notif.style.fontWeight = '500';
            notif.style.zIndex = '100020';
            notif.style.boxShadow = '0 4px 18px rgba(0,0,0,0.10)';
            notif.style.opacity = '0.97';
            notif.style.pointerEvents = 'none';
            notif.style.letterSpacing = '0.01em';
            notif.style.display = 'flex';
            notif.style.alignItems = 'center';
            notif.style.gap = '10px';
            notif.innerHTML = `<svg width="18" height="18" style="margin-right:6px;vertical-align:middle;" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="9" fill="#b5d8ff"/><path d="M9 5v5" stroke="#1766b3" stroke-width="1.7" stroke-linecap="round"/><circle cx="9" cy="13" r="1" fill="#1766b3"/></svg>Download is running in the background`;
            document.body.appendChild(notif);
            setTimeout(() => {
                notif.style.transition = 'opacity 0.5s';
                notif.style.opacity = '0';
                setTimeout(() => {
                    if (notif.parentNode) notif.parentNode.removeChild(notif);
                }, 600);
            }, 1800);
        }

        const { container, header } = this.getOrCreateS3TransferContainer();
        const updateHeaderCount = () => this.updateS3TransferHeaderCount(container, header);
        const updateLastRowBorder = () => this.updateS3TransferLastRowBorder(container, header);

        // Unique id for progress elements
        const uid = retryUid || ('s3dl_' + Math.random().toString(36).slice(2));

        // If retry, remove previous row but DO NOT call updateHeaderCount or updateLastRowBorder here
        if (retryUid) {
            const prevRow = document.getElementById(retryUid + '-row');
            if (prevRow && prevRow.parentNode) {
                prevRow.parentNode.removeChild(prevRow);
            }
            // Do NOT call updateHeaderCount or updateLastRowBorder here
        }

        // Each download is a row in the container
        const row = document.createElement('div');
        row.id = uid + '-row';
        row.dataset.transferType = 'download';
        row.style.display = container._isMinimized ? 'none' : 'flex';
        row.style.alignItems = 'center';
        row.style.gap = '10px';
        row.style.padding = '6px 0';
        row.style.fontSize = '0.97rem';
        row.style.position = 'relative';
        row.style.width = 'calc(100% + 36px)';
        row.style.marginLeft = '-18px';
        row.style.marginRight = '-18px';
        row.style.paddingLeft = '18px';
        row.style.paddingRight = '18px';
        row.style.boxSizing = 'border-box';
        row.style.borderBottom = '1px solid #f1f3f7';
        row.style.minHeight = '38px';
        row.style.maxWidth = 'none';

        container.appendChild(row);
        updateHeaderCount();
        updateLastRowBorder();

        row.innerHTML = `
            <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500;display:flex;align-items:center;min-height:28px;max-width:180px;">
                <i class="fa fa-download" style="color:#007bff;margin-right:6px;display:inline-block;vertical-align:middle;"></i>
                <span style="display:inline-block;vertical-align:middle;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:150px;">${attachment.name || "file"}</span>
            </span>
            <div style="flex:1;min-width:80px;max-width:120px;height:12px;background:#f1f3f7;border-radius:6px;overflow:hidden;display:flex;align-items:center;">
                <div id="${uid}-progress-inner" style="
                    width:0%;
                    height:100%;
                    background:linear-gradient(90deg,#007bff,#00c3ff);
                    transition:width 0.2s;
                "></div>
            </div>
            <span id="${uid}-progress-label" style="width:38px;text-align:right;color:#555;display:flex;align-items:center;justify-content:flex-end;min-height:28px;"></span>
            <button id="${uid}-cancel-btn" aria-label="Cancel" style="
                margin-left:6px;
                background: none;
                border: none;
                color: #888;
                font-size: 1.2rem;
                cursor: pointer;
                padding: 0;
                border-radius: 50%;
                width: 28px;
                height: 28px;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: background 0.15s;
            " onmouseover="this.style.background='#eee'" onmouseout="this.style.background='none'">
                <svg width="14" height="14" viewBox="0 0 18 18">
                    <line x1="4" y1="4" x2="14" y2="14" stroke="#888" stroke-width="2" stroke-linecap="round"/>
                    <line x1="14" y1="4" x2="4" y2="14" stroke="#888" stroke-width="2" stroke-linecap="round"/>
                </svg>
            </button>
            <button id="${uid}-retry-btn" aria-label="Retry" style="
                margin-left:6px;
                background: none;
                border: none;
                color: #007bff;
                font-size: 1.2rem;
                cursor: pointer;
                padding: 0;
                border-radius: 50%;
                width: 28px;
                height: 28px;
                display: none;
                align-items: center;
                justify-content: center;
                transition: background 0.15s;
            ">
                <i class="fa fa-repeat"></i>
            </button>
        `;

        let abortController = new AbortController();
        container._s3AbortControllers[uid] = abortController;

        // Set event handlers AFTER innerHTML is set
        const setCancelHandler = () => {
            const cancelBtn = row.querySelector(`#${uid}-cancel-btn`);
            if (cancelBtn) {
                cancelBtn.onclick = (e) => {
                    if (e) e.preventDefault();
                    abortController.abort();
                    delete container._s3AbortControllers[uid];
                    // Remove row immediately on cancel
                    if (row && row.parentNode) {
                        row.parentNode.removeChild(row);
                        updateLastRowBorder();
                    }
                };
            }
        };
        setCancelHandler();

        const retryBtn = row.querySelector(`#${uid}-retry-btn`);
        if (retryBtn) {
            retryBtn.onclick = (e) => {
                e.preventDefault();
                e.stopPropagation();
                // Remove previous row before retry
                if (row && row.parentNode) row.parentNode.removeChild(row);
                // Call download again with a new uid (not the same as previous)
                this.onClickDownload(attachment, null);
            };
        }

        try {
            // Always fetch as blob and trigger download, never open in new tab
            let response = await fetch(attachment.url, {
                mode: 'cors',
                signal: abortController.signal
            });
            if (!response.ok) throw new Error("Network response was not ok");
            const contentDisposition = response.headers.get('content-disposition');
            let filename = attachment.name;
            if (contentDisposition && contentDisposition.includes('filename=')) {
                const match = contentDisposition.match(/filename\*?=(?:UTF-8'')?["']?([^"';\n]+)["']?/i);
                if (match && match[1]) {
                    filename = decodeURIComponent(match[1]);
                }
            }
            const contentType = response.headers.get('content-type');
            const contentLength = response.headers.get('content-length');
            let blob;
            if (!response.body || !window.ReadableStream || !contentLength) {
                blob = await response.blob();
            } else {
                const total = parseInt(contentLength, 10);
                let loaded = 0;
                const reader = response.body.getReader();
                const chunks = [];
                while (true) {
                    const {done, value} = await reader.read();
                    if (done) break;
                    chunks.push(value);
                    loaded += value.length;
                    const percent = Math.min(100, (loaded / total) * 100);
                    const inner = row.querySelector(`#${uid}-progress-inner`);
                    const label = row.querySelector(`#${uid}-progress-label`);
                    if (inner) inner.style.width = percent + "%";
                    if (label) label.textContent = percent.toFixed(0) + "%";
                }
                blob = new Blob(chunks, { type: contentType || undefined });
            }
            // Always trigger download, never open in new tab
            const link = document.createElement("a");
            link.href = window.URL.createObjectURL(blob);
            link.download = filename || "download";
            document.body.appendChild(link);
            link.click();
            setTimeout(() => {
                window.URL.revokeObjectURL(link.href);
                document.body.removeChild(link);
            }, 100);
        } catch (e) {
            row.style.background = "#fbeaea";
            row.style.borderRadius = "0 0 10px 10px";
            const label = row.querySelector(`#${uid}-progress-label`);
            let errorMsg = "";
            if (e && (
                e.name === "AbortError" ||
                (typeof e.message === "string" && e.message.toLowerCase().includes("abort"))
            )) {
                if (label) label.textContent = "";
                errorMsg = "";
            } else {
                if (label) label.textContent = "Err";
                if (row.querySelector(`#${uid}-retry-btn`)) {
                    row.querySelector(`#${uid}-retry-btn`).style.display = "flex";
                }
                // Only show error modal if not aborted
                if (
                    e && (
                        (e.name === "AbortError") ||
                        (typeof e.message === "string" && e.message.toLowerCase().includes("abort"))
                    )
                ) {
                    // Do not show modal for user abort
                    errorMsg = "";
                } else {
                    if (e && e.response && typeof e.response.json === "function") {
                        try {
                            const errJson = await e.response.json();
                            errorMsg = errJson.error || errJson.message || e.message || e;
                        } catch {
                            errorMsg = e.message || e;
                        }
                    } else {
                        errorMsg = e && e.message ? e.message : e;
                    }
                    if (errorMsg) this.showErrorModal(errorMsg);
                }
            }
            // Re-apply cancel handler after error UI changes
            setCancelHandler();
        } finally {
            setTimeout(() => {
                if (row && row.parentNode && row.querySelector(`#${uid}-retry-btn`).style.display !== "flex") {
                    row.parentNode.removeChild(row);
                    updateLastRowBorder();
                    delete container._s3AbortControllers[uid];
                }
            }, 700);
        }
    },

    /**
     * Trigger file input dialog for S3 upload.
     */
    onClickAttachFiles(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        const input = this.fileInputRef.el;
        if (input) input.value = ""; // reset for re-upload same file
        input && input.click();
    },

    /**
     * Request a presigned POST URL from the backend for S3 upload.
     * @param {string} filename
     * @param {string} mimetype
     * @returns {Promise<{url: string, fields: object, object_name: string, bucket_id: number}>}
     */
    async getPresignedUrl(filename, mimetype) {
        const { model, resId } = this.getUrlModelAndResId();
        // Use fetch to call the backend route
        const resp = await fetch("/sgeede_amazon_s3/generate_presigned_post", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Requested-With": "XMLHttpRequest"
            },
            body: JSON.stringify({
                filename,
                mimetype,
                res_model: model,
                res_id: parseInt(resId),
            }),
            credentials: "same-origin"
        });
        const data = await resp.json();
        return data;
    },

    /**
     * Handle file input change and upload to S3 using presigned POST, with progress bar and cancel.
     */
    async onFileInputChange(ev) {
        const files = Array.from(ev.target.files || []);
        if (!files.length) return;
        const { model, resId } = this.getUrlModelAndResId();

        // Show notification for upload
        let notif = document.createElement('div');
        notif.textContent = "Upload is running in the background";
        notif.style.position = 'fixed';
        notif.style.top = '32px';
        notif.style.right = '32px';
        notif.style.background = '#eafbe7';
        notif.style.color = '#28a745';
        notif.style.padding = '13px 26px 13px 20px';
        notif.style.borderRadius = '8px';
        notif.style.fontSize = '1.05rem';
        notif.style.fontWeight = '500';
        notif.style.zIndex = '100020';
        notif.style.boxShadow = '0 4px 18px rgba(0,0,0,0.10)';
        notif.style.opacity = '0.97';
        notif.style.pointerEvents = 'none';
        notif.style.letterSpacing = '0.01em';
        notif.style.display = 'flex';
        notif.style.alignItems = 'center';
        notif.style.gap = '10px';
        notif.innerHTML = `<svg width="18" height="18" style="margin-right:6px;vertical-align:middle;" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="9" fill="#b5f7c6"/><path d="M9 5v5" stroke="#28a745" stroke-width="1.7" stroke-linecap="round"/><circle cx="9" cy="13" r="1" fill="#28a745"/></svg>Upload is running in the background`;
        document.body.appendChild(notif);
        setTimeout(() => {
            notif.style.transition = 'opacity 0.5s';
            notif.style.opacity = '0';
            setTimeout(() => {
                if (notif.parentNode) notif.parentNode.removeChild(notif);
            }, 600);
        }, 1800);

        // Use unified transfer container
        const { container, header } = this.getOrCreateS3TransferContainer();
        const updateHeaderCount = () => this.updateS3TransferHeaderCount(container, header);
        const updateLastRowBorder = () => this.updateS3TransferLastRowBorder(container, header);

        // Upload each file with progress bar
        for (const file of files) {
            const uid = 's3ul_' + Math.random().toString(36).slice(2);

            // Row UI
            const row = document.createElement('div');
            row.dataset.transferType = 'upload';
            row.style.display = container._isMinimized ? 'none' : 'flex';
            row.style.alignItems = 'center';
            row.style.gap = '10px';
            row.style.padding = '6px 0';
            row.style.fontSize = '0.97rem';
            row.style.position = 'relative';
            row.style.width = 'calc(100% + 36px)';
            row.style.marginLeft = '-18px';
            row.style.marginRight = '-18px';
            row.style.paddingLeft = '18px';
            row.style.paddingRight = '18px';
            row.style.boxSizing = 'border-box';
            row.style.borderBottom = '1px solid #f1f3f7';
            row.style.minHeight = '38px';
            row.style.maxWidth = 'none';

            container.appendChild(row);
            updateHeaderCount();
            updateLastRowBorder();

            row.innerHTML = `
                <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500;display:flex;align-items:center;min-height:28px;max-width:180px;">
                    <i class="fa fa-upload" style="color:#28a745;margin-right:6px;display:inline-block;vertical-align:middle;"></i>
                    <span style="display:inline-block;vertical-align:middle;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:150px;">${file.name || "file"}</span>
                </span>
                <div style="flex:1;min-width:80px;max-width:120px;height:12px;background:#f1f3f7;border-radius:6px;overflow:hidden;display:flex;align-items:center;">
                    <div id="${uid}-progress-inner" style="
                        width:0%;
                        height:100%;
                        background:linear-gradient(90deg,#007bff,#00c3ff);
                        transition:width 0.2s;
                    "></div>
                </div>
                <span id="${uid}-progress-label" style="width:38px;text-align:right;color:#555;display:flex;align-items:center;justify-content:flex-end;min-height:28px;"></span>
                <button id="${uid}-cancel-btn" aria-label="Cancel" style="
                    margin-left:6px;
                    background: none;
                    border: none;
                    color: #888;
                    font-size: 1.2rem;
                    cursor: pointer;
                    padding: 0;
                    border-radius: 50%;
                    width: 28px;
                    height: 28px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    transition: background 0.15s;
                " onmouseover="this.style.background='#eee'" onmouseout="this.style.background='none'">
                    <svg width="14" height="14" viewBox="0 0 18 18">
                        <line x1="4" y1="4" x2="14" y2="14" stroke="#888" stroke-width="2" stroke-linecap="round"/>
                        <line x1="14" y1="4" x2="4" y2="14" stroke="#888" stroke-width="2" stroke-linecap="round"/>
                    </svg>
                </button>
                <button id="${uid}-retry-btn" aria-label="Retry" style="
                    margin-left:6px;
                    background: none;
                    border: none;
                    color: #007bff;
                    font-size: 1.2rem;
                    cursor: pointer;
                    padding: 0;
                    border-radius: 50%;
                    width: 28px;
                    height: 28px;
                    display: none;
                    align-items: center;
                    justify-content: center;
                    transition: background 0.15s;
                ">
                    <i class="fa fa-repeat"></i>
                </button>
            `;

            let abortController = new AbortController();
            container._s3AbortControllers[uid] = abortController;

            // Set cancel handler that works with Cancel All
            row.querySelector(`#${uid}-cancel-btn`).onclick = (e) => {
                if (e) e.preventDefault();
                abortController.abort();
                delete container._s3AbortControllers[uid];
                // Remove row immediately
                if (row && row.parentNode) {
                    row.parentNode.removeChild(row);
                    updateLastRowBorder();
                }
            };

            // Set retry handler AFTER innerHTML is set
            const retryBtn = row.querySelector(`#${uid}-retry-btn`);
            if (retryBtn) {
                retryBtn.onclick = (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    if (row && row.parentNode) row.parentNode.removeChild(row);
                    // Pass updateHeaderCount and updateLastRowBorder to uploadSingleFile
                    this.uploadSingleFile(
                        file, model, resId,
                        's3ul_' + Math.random().toString(36).slice(2),
                        null, header, container,
                        updateLastRowBorder,
                        new AbortController(),
                        updateHeaderCount // <-- pass as last argument
                    );
                };
            }

            await this.uploadSingleFile(
                file, model, resId,
                uid, row, header, container,
                updateLastRowBorder,
                abortController,
                updateHeaderCount // <-- pass as last argument
            );
        }
        // Refresh file list after all uploads
        setTimeout(() => {
            this.sgeedeGetAmazonStorageFiles();
        }, 1500);
    },

    async uploadSingleFile(file, model, resId, uid, row, header, container, updateLastRowBorder, abortController, updateHeaderCount) {
        let errorMsg = "";
        abortController = abortController || new AbortController();
        container._s3AbortControllers[uid] = abortController;
        let xhr;
        let uploadSuccessful = false;
        let uploadedObjectName = null; // Track uploaded object name

        // Create row if it doesn't exist (for retry calls)
        if (!row) {
            row = document.createElement('div');
            row.id = uid + '-row';
            row.dataset.transferType = 'upload';
            row.style.display = container._isMinimized ? 'none' : 'flex';
            row.style.alignItems = 'center';
            row.style.gap = '10px';
            row.style.padding = '6px 0';
            row.style.fontSize = '0.97rem';
            row.style.position = 'relative';
            row.style.width = 'calc(100% + 36px)';
            row.style.marginLeft = '-18px';
            row.style.marginRight = '-18px';
            row.style.paddingLeft = '18px';
            row.style.paddingRight = '18px';
            row.style.boxSizing = 'border-box';
            row.style.borderBottom = '1px solid #f1f3f7';
            row.style.minHeight = '38px';
            row.style.maxWidth = 'none';

            const { container, header } = this.getOrCreateS3TransferContainer();
            if (container._isMinimized) {
                row.style.display = 'none';
            }
            container.appendChild(row);
            if (updateHeaderCount) updateHeaderCount();
            if (updateLastRowBorder) updateLastRowBorder();
        }

        try {
            // Get presigned POST
            const fetchPresignedUrl = await fetch('/sgeede_amazon_s3/generate_presigned_post', {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-Requested-With": "XMLHttpRequest"
                },
                body: JSON.stringify({
                    filename: file.name,
                    mimetype: file.type,
                    res_model: model,
                    res_id: parseInt(resId),
                }),
                credentials: "same-origin"
            });
            const presignedData = await fetchPresignedUrl.json();

            // Check presigned URL validity before upload
            if (!presignedData.result || !presignedData.result.url) {
                row.style.background = "#fbeaea";
                row.style.borderRadius = "0 0 10px 10px";
                const label = row.querySelector(`#${uid}-progress-label`);
                if (label) label.textContent = "Err";
                if (row.querySelector(`#${uid}-retry-btn`)) {
                    row.querySelector(`#${uid}-retry-btn`).style.display = "flex";
                }
                this.showErrorModal(presignedData.result.error);
                return;
            }

            const { url, fields, object_name, error } = presignedData.result;
            uploadedObjectName = object_name; // <-- Set immediately after presigned POST

            // --- Store object_name on row for Cancel All ---
            if (row) {
                row._uploadedObjectName = uploadedObjectName;
            }

            const formData = new FormData();
            for (const key in fields) {
                formData.append(key, fields[key]);
            }
            formData.append("file", file);

            await new Promise((resolve, reject) => {
                xhr = new XMLHttpRequest();

                // --- FIX: Register abort handler before sending ---
                const abortHandler = async () => {
                    if (xhr && xhr.readyState !== XMLHttpRequest.DONE) {
                        xhr.abort();
                    }
                    // If upload is 100%, delete from S3 immediately
                    const inner = row.querySelector(`#${uid}-progress-inner`);
                    if (inner && inner.style.width === "100%") {
                        // Call backend to delete object
                        if (uploadedObjectName) {
                            try {
                                await fetch('/sgeede_amazon_s3/delete_object', {
                                    method: 'POST',
                                    headers: {
                                        'Content-Type': 'application/json',
                                        'X-Requested-With': 'XMLHttpRequest'
                                    },
                                    body: JSON.stringify({ object_id: null, object_name: uploadedObjectName }),
                                    credentials: 'same-origin'
                                });
                            } catch (e) {
                                // Ignore error
                            }
                        }
                    }
                };
                abortController.signal.addEventListener("abort", abortHandler);

                xhr.open("POST", url, true);

                xhr.upload.onprogress = function(e) {
                    if (e.lengthComputable && row && row.querySelector) {
                        const percent = Math.min(100, (e.loaded / e.total) * 100);
                        const inner = row.querySelector(`#${uid}-progress-inner`);
                        const label = row.querySelector(`#${uid}-progress-label`);
                        if (inner) inner.style.width = percent + "%";
                        if (label) label.textContent = percent.toFixed(0) + "%";
                    }
                };
                
                xhr.onload = function() {
                    abortController.signal.removeEventListener("abort", abortHandler);
                    if (xhr.status >= 200 && xhr.status < 300) {
                        uploadSuccessful = true;
                        uploadedObjectName = object_name; // Save object name for possible deletion
                        resolve();
                    } else {
                        reject(new Error(error || "Upload failed"));
                    }
                };
                
                xhr.onerror = function() {
                    abortController.signal.removeEventListener("abort", abortHandler);
                    reject(new Error("Network error during upload"));
                };
                
                xhr.onabort = function() {
                    abortController.signal.removeEventListener("abort", abortHandler);
                    reject(new Error("Upload aborted"));
                };

                // --- FIX: If already aborted before sending, reject immediately ---
                if (abortController.signal.aborted) {
                    reject(new Error("Upload aborted"));
                    return;
                }

                xhr.send(formData);
            });

            // Success UI
            if (row && row.querySelector) {
                const inner = row.querySelector(`#${uid}-progress-inner`);
                const label = row.querySelector(`#${uid}-progress-label`);
                if (inner) inner.style.width = "100%";
                if (label) label.textContent = "100%";
                row.style.background = "#eafbe7";
                row.style.borderRadius = "0 0 10px 10px";
            }

            // Save metadata to sgeede.amazon.object ONLY if upload was successful and not aborted
            if (uploadSuccessful && !abortController.signal.aborted) {
                try {
                    await fetch('/sgeede_amazon_s3/create_object', {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "X-Requested-With": "XMLHttpRequest"
                        },
                        body: JSON.stringify({
                            filename: file.name,
                            mimetype: file.type,
                            res_model: model,
                            res_id: parseInt(resId),
                            object_name: object_name,
                            file_size: file.size,
                        }),
                        credentials: "same-origin",
                        signal: abortController.signal
                    });
                } catch (e) {
                    if (!abortController.signal.aborted) {
                        console.error("Failed to save S3 object metadata:", e);
                    }
                }
            }
        } catch (error) {
            if (row && row.querySelector) {
                row.style.background = "#fbeaea";
                row.style.borderRadius = "0 0 10px 10px";
                const label = row.querySelector(`#${uid}-progress-label`);
                if (error && (
                    error.name === "AbortError" ||
                    (typeof error.message === "string" && error.message.toLowerCase().includes("abort"))
                )) {
                    if (label) label.textContent = "";
                } else {
                    if (label) label.textContent = "Err";
                    const retryBtn = row.querySelector(`#${uid}-retry-btn`);
                    if (retryBtn) retryBtn.style.display = "flex";
                    
                    // Only show error modal if not aborted
                    if (
                        !(error && (
                            (error.name === "AbortError") ||
                            (typeof error.message === "string" && error.message.toLowerCase().includes("abort"))
                        ))
                    ) {
                        let errorMsg = "";
                        if (error && error.response && typeof error.response.json === "function") {
                            try {
                                const errJson = await error.response.json();
                                errorMsg = errJson.error || errJson.message || error.message || error;
                            } catch {
                                errorMsg = error.message || error;
                            }
                        } else {
                            errorMsg = error && error.message ? error.message : error;
                        }
                        if (errorMsg) this.showErrorModal(errorMsg);
                    }
                }
            }
        } finally {
            setTimeout(() => {
                // Only remove if row still exists and retry button is not visible
                if (row && row.parentNode && (!row.querySelector || !row.querySelector(`#${uid}-retry-btn`) || row.querySelector(`#${uid}-retry-btn`).style.display !== "flex")) {
                    if (row.parentNode) { // Double check parent exists
                        row.parentNode.removeChild(row);
                        if (updateLastRowBorder) updateLastRowBorder(); // Only call if function exists
                    }
                    delete container._s3AbortControllers[uid];
                }
            }, 1200);
        }
    },

    /**
     * Remove S3 file from Odoo and S3 bucket.
     */
    async onClickUnlink(attachment, ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        if (!attachment || !attachment.id) return;
        // Confirm before deleting
        if (!window.confirm(`Are you sure you want to delete "${attachment.name}"? This will remove the file from S3.`)) {
            return;
        }
        try {
            const resp = await fetch('/sgeede_amazon_s3/delete_object', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({ object_id: attachment.id }),
                credentials: 'same-origin'
            });
            const data = await resp.json();
            if (data.error) {
                this.showErrorModal(data.error);
            } else {
                this.sgeedeGetAmazonStorageFiles();
            }
        } catch (err) {
            // No error modal, just ignore
        }
    },

    /**
     * Format file size for display (bytes, KB, MB, GB).
     */
    formatFileSize(size) {
        if (typeof size !== "number" || isNaN(size)) return "";
        if (size < 1024) return size + " bytes";
        if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
        if (size < 1024 * 1024 * 1024) return (size / (1024 * 1024)).toFixed(2) + " MB";
        return (size / (1024 * 1024 * 1024)).toFixed(2) + " GB";
    },

    /**
     * Show error modal with the given message.
     */
    showErrorModal(message) {
        // Generic error modal element
        let modal = document.getElementById('generic-error-modal');
        let messageContainer, closeButton;

        // Create modal if it doesn't exist
        if (!modal) {
            modal = document.createElement('div');
            modal.id = 'generic-error-modal';
            modal.style.position = 'fixed';
            modal.style.top = '0';
            modal.style.left = '0';
            modal.style.width = '100%';
            modal.style.height = '100%';
            modal.style.backgroundColor = 'rgba(0, 0, 0, 0.7)';
            modal.style.zIndex = '100000';
            modal.style.display = 'flex';
            modal.style.alignItems = 'center';
            modal.style.justifyContent = 'center';
            modal.style.pointerEvents = 'none';

            // Modal content
            const content = document.createElement('div');
            content.style.background = '#fff';
            content.style.borderRadius = '8px';
            content.style.boxShadow = '0 4px 12px rgba(0, 0, 0, 0.15)';
            content.style.maxWidth = '500px';
            content.style.width = '90%';
            content.style.padding = '24px';
            content.style.display = 'flex';
            content.style.flexDirection = 'column';
            content.style.gap = '16px';
            content.style.pointerEvents = 'auto';

            // Message container
            messageContainer = document.createElement('div');
            messageContainer.style.fontSize = '1rem';
            messageContainer.style.color = '#333';
            messageContainer.style.lineHeight = '1.4';
            messageContainer.style.wordBreak = 'break-word';

            // Close button
            closeButton = document.createElement('button');
            closeButton.textContent = 'Close';
            closeButton.style.background = '#007bff';
            closeButton.style.color = '#fff';
            closeButton.style.border = 'none';
            closeButton.style.borderRadius = '4px';
            closeButton.style.padding = '10px 16px';
            closeButton.style.cursor = 'pointer';
            closeButton.style.fontSize = '0.9rem';
            closeButton.style.transition = 'background 0.3s';
            closeButton.onclick = () => {
                modal.style.display = 'none';
            };
            closeButton.onmouseover = () => {
                closeButton.style.background = '#0056b3';
            };
            closeButton.onmouseout = () => {
                closeButton.style.background = '#007bff';
            };

            content.appendChild(messageContainer);
            content.appendChild(closeButton);
            modal.appendChild(content);
            document.body.appendChild(modal);
        }

        // Set message and show modal
        messageContainer.innerHTML = message;
        modal.style.display = 'flex';

        // Auto-close after 5 seconds
        setTimeout(() => {
            if (modal.style.display !== 'none') {
                modal.style.display = 'none';
            }
        }, 5000);
    },

    /**
     * Copy the S3 file URL to clipboard and show notification.
     */
    onClickShareLink(attachment, ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        if (!attachment || !attachment.url) return;
        // Copy to clipboard
        if (navigator.clipboard) {
            navigator.clipboard.writeText(attachment.url).then(() => {
                // Show notification
                let notif = document.createElement('div');
                notif.textContent = "Link copied to clipboard";
                notif.style.position = 'fixed';
                notif.style.top = '32px';
                notif.style.right = '32px';
                notif.style.background = '#eaf4ff';
                notif.style.color = '#1766b3';
                notif.style.padding = '13px 26px 13px 20px';
                notif.style.borderRadius = '8px';
                notif.style.fontSize = '1.05rem';
                notif.style.fontWeight = '500';
                notif.style.zIndex = '100020';
                notif.style.boxShadow = '0 4px 18px rgba(0,0,0,0.10)';
                notif.style.opacity = '0.97';
                notif.style.pointerEvents = 'none';
                notif.style.letterSpacing = '0.01em';
                notif.style.display = 'flex';
                notif.style.alignItems = 'center';
                notif.style.gap = '10px';
                notif.innerHTML = `<svg width="18" height="18" style="margin-right:6px;vertical-align:middle;" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="9" fill="#b5d8ff"/><path d="M9 5v5" stroke="#1766b3" stroke-width="1.7" stroke-linecap="round"/><circle cx="9" cy="13" r="1" fill="#1766b3"/></svg>Link copied to clipboard`;
                document.body.appendChild(notif);
                setTimeout(() => {
                    notif.style.transition = 'opacity 0.5s';
                    notif.style.opacity = '0';
                    setTimeout(() => {
                        if (notif.parentNode) notif.parentNode.removeChild(notif);
                    }, 600);
                }, 1800);
            });
        } else {
            // Fallback for older browsers
            const tempInput = document.createElement('input');
            tempInput.value = attachment.url;
            document.body.appendChild(tempInput);
            tempInput.select();
            document.execCommand('copy');
            document.body.removeChild(tempInput);
        }
    },

});