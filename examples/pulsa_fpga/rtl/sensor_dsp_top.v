module sensor_dsp_top (
    input  wire               clk,
    input  wire               rst,
    input  wire               valid_in,
    input  wire signed [15:0] raw_i,
    input  wire signed [15:0] raw_q,
    input  wire signed [15:0] c0,
    input  wire signed [15:0] c1,
    input  wire signed [15:0] c2,
    input  wire signed [15:0] c3,
    input  wire [7:0]         cfar_alpha_q4,
    input  wire [15:0]        cfar_min_thresh,
    input  wire signed [15:0] meas_x,
    input  wire signed [15:0] meas_y,
    input  wire [7:0]         trk_alpha_q8,
    input  wire [7:0]         trk_beta_q8,
    output wire               det_valid,
    output wire               detect,
    output wire [15:0]        det_mag,
    output wire               trk_valid,
    output wire signed [15:0] est_x,
    output wire signed [15:0] est_y,
    output wire signed [15:0] vel_x,
    output wire signed [15:0] vel_y,
    output wire               tx_valid,
    output wire [7:0]         tx_byte,
    output wire               tx_last
);

    wire               fi_v;
    wire               fq_v;
    wire signed [15:0] fi;
    wire signed [15:0] fq;

    wire               mag_v;
    wire [15:0]        mag_val;

    wire [15:0]        det_thr;
    wire               packer_busy;

    reg                has_tracked;
    reg  [15:0]        latched_mag;

    wire det_fire = det_valid && detect;

    fir4_filter u_fir_i (
        .clk       (clk),
        .rst       (rst),
        .valid_in  (valid_in),
        .x_in      (raw_i),
        .c0        (c0),
        .c1        (c1),
        .c2        (c2),
        .c3        (c3),
        .valid_out (fi_v),
        .y_out     (fi)
    );

    fir4_filter u_fir_q (
        .clk       (clk),
        .rst       (rst),
        .valid_in  (valid_in),
        .x_in      (raw_q),
        .c0        (c0),
        .c1        (c1),
        .c2        (c2),
        .c3        (c3),
        .valid_out (fq_v),
        .y_out     (fq)
    );

    iq_mag u_iq_mag (
        .clk       (clk),
        .rst       (rst),
        .valid_in  (fi_v),
        .i_in      (fi),
        .q_in      (fq),
        .valid_out (mag_v),
        .mag_out   (mag_val)
    );

    cfar_detect u_cfar (
        .clk        (clk),
        .rst        (rst),
        .valid_in   (mag_v),
        .cell_in    (mag_val),
        .alpha_q4   (cfar_alpha_q4),
        .min_thresh (cfar_min_thresh),
        .valid_out  (det_valid),
        .detect     (detect),
        .cut_mag    (det_mag),
        .threshold  (det_thr)
    );

    always @(posedge clk) begin
        if (rst) begin
            has_tracked <= 1'b0;
            latched_mag <= 16'd0;
        end else if (det_fire) begin
            has_tracked <= 1'b1;
            latched_mag <= det_mag;
        end
    end

    ab_tracker u_tracker (
        .clk        (clk),
        .rst        (rst),
        .valid_in   (det_fire),
        .init_track (!has_tracked),
        .meas_x     (meas_x),
        .meas_y     (meas_y),
        .alpha_q8   (trk_alpha_q8),
        .beta_q8    (trk_beta_q8),
        .valid_out  (trk_valid),
        .est_x      (est_x),
        .est_y      (est_y),
        .vel_x      (vel_x),
        .vel_y      (vel_y)
    );

    frame_packer u_packer (
        .clk      (clk),
        .rst      (rst),
        .start    (trk_valid && !packer_busy),
        .track_id (2'd0),
        .pos_x    (est_x),
        .pos_y    (est_y),
        .mag      (latched_mag),
        .busy     (packer_busy),
        .tx_valid (tx_valid),
        .tx_byte  (tx_byte),
        .tx_last  (tx_last)
    );

endmodule
