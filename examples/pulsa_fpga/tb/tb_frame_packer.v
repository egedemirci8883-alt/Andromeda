`timescale 1ns/1ps
module tb_frame_packer;
    reg clk = 0, rst = 1, start = 0;
    reg [1:0] track_id = 0;
    reg signed [15:0] pos_x = 0, pos_y = 0;
    reg [15:0] mag = 0;
    wire busy, tx_valid, tx_last;
    wire [7:0] tx_byte;
    integer pass_cnt = 0, fail_cnt = 0, idx, cyc, b;
    reg [7:0] pkt [0:10];
    reg [15:0] ref_crc;

    frame_packer dut(.clk(clk), .rst(rst), .start(start), .track_id(track_id), .pos_x(pos_x), .pos_y(pos_y), .mag(mag),
                     .busy(busy), .tx_valid(tx_valid), .tx_byte(tx_byte), .tx_last(tx_last));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL packer: %0s", msg); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(busy === 1'b0 && tx_valid === 1'b0 && tx_last === 1'b0, "reset");
        @(negedge clk); rst = 0;

        // Send frame: track_id=2, pos_x=500 (0x01F4), pos_y=-200 (0xFF38), mag=1000 (0x03E8)
        track_id = 2'd2; pos_x = 16'sd500; pos_y = -16'sd200; mag = 16'd1000; start = 1'b1;
        @(posedge clk); #1;
        @(negedge clk); start = 1'b0;

        idx = 0;
        for (cyc = 0; cyc < 20; cyc = cyc + 1) begin
            if (tx_valid === 1'b1) begin
                if (idx < 11) pkt[idx] = tx_byte;
                if (idx == 10) chk(tx_last === 1'b1, "last_on_10");
                else chk(tx_last === 1'b0, "not_last");
                idx = idx + 1;
                if (tx_last === 1'b1) cyc = 20;
            end
            @(posedge clk); #1;
        end
        chk(idx === 11, "len_11");
        chk(pkt[0] === 8'hA5 && pkt[1] === 8'h5A && pkt[2] === 8'h02, "hdr");
        chk(pkt[3] === 8'h01 && pkt[4] === 8'hF4, "pos_x");
        chk(pkt[5] === 8'hFF && pkt[6] === 8'h38, "pos_y");
        chk(pkt[7] === 8'h03 && pkt[8] === 8'hE8, "mag");

        // Verify CRC-16/CCITT-FALSE over bytes 0..8
        ref_crc = 16'hFFFF;
        for (cyc = 0; cyc < 9; cyc = cyc + 1) begin
            for (b = 7; b >= 0; b = b - 1) begin
                if (ref_crc[15] ^ pkt[cyc][b]) ref_crc = (ref_crc << 1) ^ 16'h1021;
                else ref_crc = (ref_crc << 1);
            end
        end
        chk(pkt[9] === ref_crc[15:8] && pkt[10] === ref_crc[7:0], "crc_match");

        // Ensure busy clears
        @(posedge clk); #1;
        chk(busy === 1'b0 && tx_valid === 1'b0, "idle_after");

        $display("RESULT frame_packer PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule
