`timescale 1ns/1ps
module tb_sensor_dsp_top;
    reg clk = 0, rst = 1, valid_in = 0;
    reg signed [15:0] raw_i = 0, raw_q = 0;
    reg signed [15:0] c0 = 16'sd256, c1 = 0, c2 = 0, c3 = 0;
    reg [7:0] cfar_alpha_q4 = 8'd32;
    reg [15:0] cfar_min_thresh = 16'd50;
    reg signed [15:0] meas_x = 16'sd500, meas_y = -16'sd200;
    reg [7:0] trk_alpha_q8 = 8'd128, trk_beta_q8 = 8'd64;
    wire det_valid, detect, trk_valid, tx_valid, tx_last;
    wire [15:0] det_mag;
    wire signed [15:0] est_x, est_y, vel_x, vel_y;
    wire [7:0] tx_byte;

    integer pass_cnt = 0, fail_cnt = 0, cyc, det_cnt = 0, trk_cnt = 0, pkt_cnt = 0, idx = 0, b;
    reg [7:0] pkt [0:10];
    reg [15:0] ref_crc;

    sensor_dsp_top dut(
        .clk(clk), .rst(rst), .valid_in(valid_in), .raw_i(raw_i), .raw_q(raw_q),
        .c0(c0), .c1(c1), .c2(c2), .c3(c3),
        .cfar_alpha_q4(cfar_alpha_q4), .cfar_min_thresh(cfar_min_thresh),
        .meas_x(meas_x), .meas_y(meas_y), .trk_alpha_q8(trk_alpha_q8), .trk_beta_q8(trk_beta_q8),
        .det_valid(det_valid), .detect(detect), .det_mag(det_mag),
        .trk_valid(trk_valid), .est_x(est_x), .est_y(est_y), .vel_x(vel_x), .vel_y(vel_y),
        .tx_valid(tx_valid), .tx_byte(tx_byte), .tx_last(tx_last)
    );
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL top: %0s", msg); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        @(negedge clk); rst = 0; valid_in = 1;

        // Burst 1: 5 noise (100,0), 1 peak (1000,0), 18 noise (100,0) with meas=(500,-200)
        // Burst 2: 1 peak (1200,0) at cyc 26, 20 noise (100,0) with meas=(600,-100)
        for (cyc = 1; cyc <= 55; cyc = cyc + 1) begin
            @(negedge clk);
            if (cyc >= 24) begin meas_x = 16'sd600; meas_y = -16'sd100; end
            if (cyc == 6) begin raw_i = 16'sd1000; raw_q = 16'sd0; end
            else if (cyc == 26) begin raw_i = 16'sd1200; raw_q = 16'sd0; end
            else begin raw_i = 16'sd100; raw_q = 16'sd0; end
            @(posedge clk); #1;

            if (det_valid && detect) begin
                det_cnt = det_cnt + 1;
                if (det_cnt == 1) chk(det_mag === 16'd1000, "det1_mag");
                if (det_cnt == 2) chk(det_mag === 16'd1200, "det2_mag");
            end
            if (trk_valid) begin
                trk_cnt = trk_cnt + 1;
                if (trk_cnt == 1) chk(est_x === 16'sd500 && est_y === -16'sd200 && vel_x === 16'sd0 && vel_y === 16'sd0, "trk1");
                if (trk_cnt == 2) chk(est_x === 16'sd550 && est_y === -16'sd150 && vel_x === 16'sd25 && vel_y === 16'sd25, "trk2");
            end
            if (tx_valid) begin
                if (idx < 11) pkt[idx] = tx_byte;
                idx = idx + 1;
                if (tx_last) begin
                    pkt_cnt = pkt_cnt + 1;
                    chk(idx === 11 && pkt[0] === 8'hA5 && pkt[1] === 8'h5A, "pkt_hdr");
                    ref_crc = 16'hFFFF;
                    for (idx = 0; idx < 9; idx = idx + 1) begin
                        for (b = 7; b >= 0; b = b - 1) begin
                            if (ref_crc[15] ^ pkt[idx][b]) ref_crc = (ref_crc << 1) ^ 16'h1021;
                            else ref_crc = (ref_crc << 1);
                        end
                    end
                    chk(pkt[9] === ref_crc[15:8] && pkt[10] === ref_crc[7:0], "pkt_crc");
                    idx = 0;
                end
            end
        end
        chk(det_cnt === 2, "two_detections");
        chk(trk_cnt === 2, "two_tracks");
        chk(pkt_cnt === 2, "two_packets");
        $display("RESULT sensor_dsp_top PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule
